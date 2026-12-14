LOCAL_PATH := $(call my-dir)
include $(CLEAR_VARS)
LOCAL_MODULE := featureprobe
LOCAL_SRC_FILES := featureprobe.cpp
LOCAL_CPPFLAGS := -std=c++17
include $(BUILD_SHARED_LIBRARY)
