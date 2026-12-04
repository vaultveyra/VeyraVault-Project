#!/usr/bin/env python3
"""Read-only Stage 9.13 Release dependency/license and local Bcore asset audit."""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import re
import subprocess
import sys
import zipfile
from pathlib import Path, PurePosixPath
import xml.etree.ElementTree as ET


LICENSE_BASENAME = re.compile(
    r"^(license|licence|notice|copying|copyright|authors)(?:[._-].*)?$",
    re.IGNORECASE,
)
SOURCE_EXTENSIONS = {".c", ".h", ".cc", ".cpp", ".java", ".kt", ".mk", ".gradle", ".kts"}
MAX_NESTED_ARCHIVE = 24 * 1024 * 1024


def digest_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def digest_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def license_name(name: str) -> bool:
    return bool(LICENSE_BASENAME.match(PurePosixPath(name.replace("\\", "/")).name))


def read_zip_entry_hash(zf: zipfile.ZipFile, info: zipfile.ZipInfo) -> tuple[int, str]:
    h = hashlib.sha256()
    total = 0
    with zf.open(info, "r") as stream:
        for chunk in iter(lambda: stream.read(256 * 1024), b""):
            total += len(chunk)
            h.update(chunk)
    return total, h.hexdigest()


def bounded_text(data: bytes, limit: int = 32768) -> str:
    return data[:limit].decode("utf-8", errors="replace")


def properties_dict(data: bytes) -> dict[str, str]:
    result: dict[str, str] = {}
    for raw in bounded_text(data, 16384).splitlines():
        line = raw.strip()
        if not line or line.startswith(("#", "!")) or "=" not in line:
            continue
        key, value = line.split("=", 1)
        result[key.strip()] = value.strip()
    return result


def scan_zip_bytes(raw: bytes, label: str, depth: int = 0) -> dict:
    result = {"archive": label, "valid_zip": False, "entry_count": 0,
              "license_entries": [], "embedded_coordinates": [], "metadata": []}
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as zf:
            infos = zf.infolist()
            result["valid_zip"] = True
            result["entry_count"] = len(infos)
            for info in infos:
                name = info.filename
                normalized = name.replace("\\", "/")
                low = normalized.lower()
                if license_name(normalized):
                    size, sha = read_zip_entry_hash(zf, info)
                    result["license_entries"].append(
                        {"path": normalized, "size": size, "sha256": sha}
                    )
                if low.endswith("meta-inf/maven/") or low.endswith("meta-inf/"):
                    continue
                if low.endswith("pom.properties"):
                    data = zf.read(info)[:16384]
                    props = properties_dict(data)
                    if any(k in props for k in ("groupId", "artifactId", "version")):
                        result["embedded_coordinates"].append(
                            {"path": normalized, "properties": props}
                        )
                elif low.endswith("manifest.mf"):
                    text = bounded_text(zf.read(info), 16384)
                    selected = []
                    for line in text.splitlines():
                        if re.match(
                            r"(?i)^(implementation|specification|bundle|automatic-module-name|created-by|built-by|build-jdk)",
                            line.strip(),
                        ):
                            selected.append(line.strip()[:240])
                    if selected:
                        result["metadata"].append(
                            {"path": normalized, "selected_manifest_fields": selected[:20]}
                        )
                elif low.endswith("aar-metadata.properties"):
                    result["metadata"].append(
                        {"path": normalized, "aar_metadata": properties_dict(zf.read(info))}
                    )
                elif (
                    depth < 2
                    and (low == "classes.jar" or low.endswith("/classes.jar") or re.search(r"(^|/)libs/[^/]+\.jar$", low))
                    and info.file_size <= MAX_NESTED_ARCHIVE
                ):
                    nested = zf.read(info)
                    nested_result = scan_zip_bytes(
                        nested, label + "!/" + normalized, depth + 1
                    )
                    if nested_result["valid_zip"] and (
                        nested_result["license_entries"]
                        or nested_result["embedded_coordinates"]
                    ):
                        result.setdefault("nested_archives", []).append(nested_result)
    except (zipfile.BadZipFile, OSError, RuntimeError, ValueError) as exc:
        result["error"] = type(exc).__name__ + ": " + str(exc)[:240]
    return result


def scan_archive(path: Path) -> dict:
    if not path.is_file():
        return {"archive": str(path), "status": "MISSING"}
    try:
        with path.open("rb") as stream:
            prefix = stream.read(4)
        if prefix[:2] == b"PK":
            return scan_zip_bytes(path.read_bytes(), str(path))
        return {"archive": str(path), "status": "NOT_ZIP"}
    except OSError as exc:
        return {"archive": str(path), "status": "READ_ERROR", "error": str(exc)[:240]}


def xml_child_text(node: ET.Element, wanted: str) -> str | None:
    for child in list(node):
        if child.tag.rsplit("}", 1)[-1] == wanted:
            return (child.text or "").strip() or None
    return None


def find_cached_pom(cache: Path, group: str, module: str, version: str) -> list[Path]:
    base = cache / group / module / version
    if not base.exists():
        return []
    return sorted(p for p in base.rglob("*.pom") if p.is_file())


def find_cached_module_metadata(cache: Path, group: str, module: str, version: str) -> list[Path]:
    base = cache / group / module / version
    if not base.exists():
        return []
    return sorted(p for p in base.rglob("*.module") if p.is_file())


def gradle_module_metadata(path: Path) -> dict:
    out = {"path": str(path), "size": path.stat().st_size, "sha256": digest_file(path)}
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
        variants = document.get("variants", [])
        out["formatVersion"] = document.get("formatVersion")
        out["component"] = document.get("component")
        out["variants"] = [
            {
                "name": variant.get("name"),
                "attributes": variant.get("attributes", {}),
                "files": [f.get("name") for f in variant.get("files", [])],
                "available_at": variant.get("available-at"),
            }
            for variant in variants
        ]
    except (OSError, json.JSONDecodeError) as exc:
        out["parse_error"] = type(exc).__name__ + ": " + str(exc)[:240]
    return out


def pom_metadata(path: Path) -> dict:
    out = {"path": str(path), "size": path.stat().st_size, "sha256": digest_file(path)}
    try:
        root = ET.parse(path).getroot()
        parent_node = next(
            (n for n in list(root) if n.tag.rsplit("}", 1)[-1] == "parent"), None
        )
        out["project_coordinates"] = {
            "groupId": xml_child_text(root, "groupId"),
            "artifactId": xml_child_text(root, "artifactId"),
            "version": xml_child_text(root, "version"),
        }
        out["parent"] = None
        if parent_node is not None:
            out["parent"] = {
                "groupId": xml_child_text(parent_node, "groupId"),
                "artifactId": xml_child_text(parent_node, "artifactId"),
                "version": xml_child_text(parent_node, "version"),
            }
        licenses = []
        scm = None
        for node in root.iter():
            tag = node.tag.rsplit("}", 1)[-1]
            if tag == "license":
                licenses.append({
                    "name": xml_child_text(node, "name"),
                    "url": xml_child_text(node, "url"),
                    "distribution": xml_child_text(node, "distribution"),
                })
            elif tag == "scm":
                scm = {
                    "url": xml_child_text(node, "url"),
                    "connection": xml_child_text(node, "connection"),
                    "developerConnection": xml_child_text(node, "developerConnection"),
                    "tag": xml_child_text(node, "tag"),
                }
        out["pom_licenses"] = licenses
        out["scm"] = scm
        out["project_url"] = xml_child_text(root, "url")
        out["packaging"] = xml_child_text(root, "packaging")
    except (ET.ParseError, OSError) as exc:
        out["parse_error"] = type(exc).__name__ + ": " + str(exc)[:240]
    return out


def print_json(label: str, value) -> None:
    print(label + "=" + json.dumps(value, sort_keys=True, ensure_ascii=False))


def archive_member_summary(path: Path) -> dict:
    summary = scan_archive(path)
    if path.suffix.lower() == ".a" and path.is_file():
        try:
            proc = subprocess.run(
                ["ar", "t", str(path)], capture_output=True, text=True, timeout=15, check=False
            )
            summary["ar_table_status"] = "OK" if proc.returncode == 0 else "UNAVAILABLE"
            summary["ar_members"] = proc.stdout.splitlines()[:100] if proc.returncode == 0 else []
        except (OSError, subprocess.TimeoutExpired) as exc:
            summary["ar_table_status"] = "UNAVAILABLE: " + type(exc).__name__
        raw = path.read_bytes()
        versions = sorted(set(
            match.decode("ascii", errors="ignore")
            for match in re.findall(rb"Dobby[-_][A-Za-z0-9._-]{5,80}", raw)
        ))
        if versions:
            summary["selected_version_markers"] = versions[:20]
    return summary


def header_markers(path: Path) -> list[str]:
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()[:50]
    except OSError:
        return []
    markers = []
    pattern = re.compile(
        r"SPDX|copyright|licen[cs]e|permission|Apache|MIT License|GNU General Public License",
        re.IGNORECASE,
    )
    for index, line in enumerate(lines, start=1):
        if pattern.search(line):
            markers.append(f"{index}:{line.strip()[:220]}")
        if len(markers) >= 8:
            break
    return markers


def local_file_report(engine: Path, rel: str) -> dict:
    path = engine / rel
    if not path.is_file():
        return {"path": rel, "status": "MISSING"}
    report = {
        "path": rel,
        "status": "FOUND",
        "size": path.stat().st_size,
        "sha256": digest_file(path),
    }
    if path.suffix.lower() in {".jar", ".aar", ".zip", ".a"}:
        report["container"] = archive_member_summary(path)
    elif path.suffix.lower() in SOURCE_EXTENSIONS or path.name == "LICENSE":
        report["header_license_markers"] = header_markers(path)
    return report


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--engine", required=True, type=Path)
    parser.add_argument("--graph", required=True, type=Path)
    args = parser.parse_args()
    engine = args.engine.resolve()
    graph_path = args.graph.resolve()

    print("STAGE_9_13_AUDIT=START")
    if not graph_path.is_file():
        print("AUDIT_COMPLETENESS=FAIL")
        print("GRAPH_JSON=MISSING")
        return 2
    try:
        graph = json.loads(graph_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print("AUDIT_COMPLETENESS=FAIL")
        print("GRAPH_JSON_ERROR=" + type(exc).__name__)
        return 2

    modules = graph.get("modules", [])
    artifacts = graph.get("artifacts", [])
    projects = graph.get("projects", [])
    print_json("RESOLVED_EXTERNAL_MODULE_COUNT", len(modules))
    print_json("RESOLVED_PROJECT_COMPONENTS", projects)
    print_json("RESOLVED_MODULE_COMPONENTS", modules)
    print("RESOLVED_EXTERNAL_ARTIFACT_COUNT_RAW=" + str(len(artifacts)))

    cache = Path.home() / ".gradle" / "caches" / "modules-2" / "files-2.1"
    artifact_by_coord: dict[str, list[dict]] = {}
    unique_artifacts = []
    seen_artifact_files = set()
    for item in artifacts:
        coord = ":".join(
            str(item.get(k, "")) for k in ("group", "module", "version")
        )
        raw_file = str(item.get("file", ""))
        identity = (coord, os.path.realpath(raw_file) if raw_file else raw_file)
        if identity in seen_artifact_files:
            continue
        seen_artifact_files.add(identity)
        unique_artifacts.append(item)
        artifact_by_coord.setdefault(coord, []).append(item)
    print("RESOLVED_EXTERNAL_ARTIFACT_COUNT_UNIQUE=" + str(len(unique_artifacts)))

    module_audit = []
    unresolved_pom_count = 0
    unresolved_artifact_count = 0
    for module in sorted(modules, key=lambda x: (x.get("group", ""), x.get("module", ""), x.get("version", ""))):
        group, name, version = module.get("group"), module.get("module"), module.get("version")
        coord = f"{group}:{name}:{version}"
        entry = {"coordinate": coord, "pom": {}, "artifacts": []}
        module_files = find_cached_module_metadata(cache, group, name, version)
        entry["gradle_module_metadata"] = [gradle_module_metadata(p) for p in module_files]
        poms = find_cached_pom(cache, group, name, version)
        if not poms:
            entry["pom"] = {"status": "MISSING_UNRESOLVED"}
            unresolved_pom_count += 1
        else:
            entry["pom"] = {"status": "FOUND", "candidates": [pom_metadata(p) for p in poms]}
            for pom in poms:
                parent = pom_metadata(pom).get("parent")
                if parent and all(parent.get(k) for k in ("groupId", "artifactId", "version")):
                    parent_poms = find_cached_pom(
                        cache, parent["groupId"], parent["artifactId"], parent["version"]
                    )
                    entry["pom"].setdefault("parent_pom_evidence", []).append({
                        "coordinates": parent,
                        "status": "FOUND" if parent_poms else "MISSING_UNRESOLVED",
                        "candidates": [pom_metadata(p) for p in parent_poms],
                    })
        module_artifacts = artifact_by_coord.get(coord, [])
        if not module_artifacts:
            pom_packaging = [
                candidate.get("packaging")
                for pom in poms
                for candidate in [pom_metadata(pom)]
                if candidate.get("packaging")
            ]
            redirects = [
                variant.get("available_at")
                for module_doc in entry["gradle_module_metadata"]
                for variant in module_doc.get("variants", [])
                if variant.get("available_at")
            ]
            if redirects:
                entry["artifacts"].append({
                    "status": "GRADLE_VARIANT_REDIRECT_NO_DIRECT_FILE",
                    "available_at": redirects,
                    "pom_packaging": sorted(set(pom_packaging)),
                })
            elif pom_packaging and all(value.lower() == "pom" for value in pom_packaging):
                entry["artifacts"].append({
                    "status": "POM_ONLY_COMPONENT_NO_BINARY_PAYLOAD_EXPECTED",
                    "pom_packaging": sorted(set(pom_packaging)),
                })
            else:
                entry["artifacts"].append({"status": "NO_RESOLVED_FILE_UNRESOLVED"})
                unresolved_artifact_count += 1
        for item in module_artifacts:
            file_path = Path(item.get("file", ""))
            artifact_record = {
                "filename": file_path.name,
                "path": str(file_path),
                "status": "FOUND" if file_path.is_file() else "MISSING_UNRESOLVED",
            }
            if file_path.is_file():
                artifact_record.update({
                    "size": file_path.stat().st_size,
                    "sha256": digest_file(file_path),
                    "archive": scan_archive(file_path),
                })
            else:
                unresolved_artifact_count += 1
            entry["artifacts"].append(artifact_record)
        module_audit.append(entry)

    print_json("MODULE_LICENSE_AND_ARTIFACT_AUDIT", module_audit)
    print("POM_MISSING_OR_UNRESOLVED_COUNT=" + str(unresolved_pom_count))
    print("ARTIFACT_MISSING_OR_UNRESOLVED_COUNT=" + str(unresolved_artifact_count))

    local_paths = [
        "LICENSE",
        "Bcore/src/main/assets/empty.jar",
        "Bcore/src/main/assets/junit.jar",
        "Bcore/src/main/cpp/Dobby/arm64-v8a/libdobby.a",
        "Bcore/src/main/cpp/Dobby/armeabi-v7a/libdobby.a",
        "Bcore/src/main/cpp/Dobby/dobby.h",
        "Bcore/src/main/cpp/xdl/xdl.c",
        "Bcore/src/main/cpp/xdl/xdl_iterate.c",
        "Bcore/src/main/cpp/xdl/xdl_linker.c",
        "Bcore/src/main/cpp/xdl/xdl_lzma.c",
        "Bcore/src/main/cpp/xdl/xdl_util.c",
        "Bcore/src/main/cpp/xdl.h",
        "Bcore/src/main/cpp/Android.mk",
        "Bcore/src/main/java/top/niunaijun/blackbox/core/system/JarConfig.java",
        "Bcore/src/main/java/top/niunaijun/blackbox/core/system/JarManager.java",
    ]
    xdl_dir = engine / "Bcore/src/main/cpp/xdl"
    if xdl_dir.is_dir():
        local_paths.extend(
            str(p.relative_to(engine).as_posix())
            for p in sorted(xdl_dir.rglob("*.h")) if p.is_file()
        )
    reflection_dir = engine / "black-reflection/src/main"
    if reflection_dir.is_dir():
        local_paths.extend(
            str(p.relative_to(engine).as_posix())
            for p in sorted(reflection_dir.rglob("*"))
            if p.is_file() and p.suffix.lower() in SOURCE_EXTENSIONS
        )

    local_reports = []
    seen = set()
    for rel in local_paths:
        if rel in seen:
            continue
        seen.add(rel)
        local_reports.append(local_file_report(engine, rel))
    print("LOCAL_BCORE_AND_ENGINE_FILE_COUNT=" + str(len(local_reports)))
    print_json("LOCAL_BCORE_AND_ENGINE_FILES", local_reports)

    license_files = []
    for root_name in ("Bcore", "black-reflection"):
        root = engine / root_name
        if not root.is_dir():
            continue
        for current, dirs, files in os.walk(root):
            dirs[:] = [d for d in dirs if d not in {".git", "build", ".gradle"}]
            for filename in files:
                if license_name(filename):
                    p = Path(current) / filename
                    rel = p.relative_to(engine).as_posix()
                    license_files.append({
                        "path": rel, "size": p.stat().st_size, "sha256": digest_file(p)
                    })
    print_json("LOCAL_COMPONENT_LICENSE_NOTICE_FILES", license_files)

    android_mk = engine / "Bcore/src/main/cpp/Android.mk"
    if android_mk.is_file():
        lines = android_mk.read_text(encoding="utf-8", errors="replace").splitlines()
        selected = [
            f"{i}:{line.strip()[:240]}"
            for i, line in enumerate(lines, start=1)
            if re.search(r"LOCAL_(STATIC_LIBRARIES|SRC_FILES|MODULE|PATH)|BUILD_(STATIC|SHARED)_LIBRARY", line)
        ]
        print_json("ANDROID_MK_LINK_AND_SOURCE_DECLARATIONS", selected[:100])
    for rel in (
        "Bcore/src/main/java/top/niunaijun/blackbox/core/system/JarConfig.java",
        "Bcore/src/main/java/top/niunaijun/blackbox/core/system/JarManager.java",
    ):
        p = engine / rel
        if p.is_file():
            lines = p.read_text(encoding="utf-8", errors="replace").splitlines()
            selected = [
                f"{i}:{line.strip()[:220]}"
                for i, line in enumerate(lines, start=1)
                if re.search(r"empty\.jar|junit\.jar|JarManager|AssetManager|open\(", line)
            ]
            print_json("JAR_ASSET_USAGE_" + p.name, selected[:60])

    app_gradle = engine / "app/build.gradle"
    exclusions = {"META-INF/LICENSE": False, "META-INF/NOTICE": False}
    if app_gradle.is_file():
        build_text = app_gradle.read_text(encoding="utf-8", errors="replace")
        for marker in exclusions:
            exclusions[marker] = marker in build_text
    print_json("GENERATED_APP_META_INF_EXCLUSIONS", exclusions)

    # Audit collection can complete while distribution remains blocked by unresolved provenance/notice evidence.
    required_missing = [
        row["path"] for row in local_reports if row["status"] == "MISSING"
    ]
    collection_ok = bool(modules) and len(module_audit) == len(modules) and not required_missing and unresolved_artifact_count == 0
    # Exact artifact/POM absence is recorded rather than hidden; all selected coordinates remain represented.
    print("LOCAL_REQUIRED_PATHS_MISSING=" + json.dumps(required_missing))
    print("POM_UNRESOLVED_IS_REPORTED=" + ("YES" if unresolved_pom_count else "NO"))
    print("ARTIFACT_UNRESOLVED_IS_REPORTED=" + ("YES" if unresolved_artifact_count else "NO"))
    print("AUDIT_COMPLETENESS=" + ("PASS" if collection_ok else "PARTIAL"))
    print("REDISTRIBUTION_CLEARANCE=BLOCKED")
    print("BLOCKER=Existing unsigned Release APK has zero LICENSE/LICENCE/NOTICE/COPYING archive entries.")
    print("BLOCKER=Bcore empty.jar origin, exact identity and license/notice are unresolved.")
    print("BLOCKER=Bcore junit.jar exact artifact identity, version and embedded license scope remain unresolved.")
    print("BLOCKER=Prebuilt Dobby archives lack reproducible source/build provenance and an embedded notice.")
    print("BLOCKER=Local xDL source ancestry and retained MIT copyright/license attribution remain unresolved.")
    print("BLOCKER=Generated VeyraVault app build excludes META-INF/LICENSE and META-INF/NOTICE; no verified alternate notice delivery exists.")
    print("STAGE_9_13_AUDIT=END")
    return 0 if collection_ok else 1


if __name__ == "__main__":
    sys.exit(main())
