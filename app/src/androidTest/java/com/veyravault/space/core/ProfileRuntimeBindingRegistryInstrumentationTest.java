package com.veyravault.space.core;

import androidx.test.ext.junit.runners.AndroidJUnit4;

import org.junit.After;
import org.junit.Before;
import org.junit.Test;
import org.junit.runner.RunWith;

import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertTrue;

@RunWith(AndroidJUnit4.class)
public class ProfileRuntimeBindingRegistryInstrumentationTest {
    private static final String PROCESS_ALPHA = "com.example.binding.alpha";
    private static final String PROCESS_BETA = "com.example.binding.beta";
    private static final String TOKEN_ONE = "00000000-0000-0000-0000-000000000001";
    private static final String TOKEN_TWO = "00000000-0000-0000-0000-000000000002";
    private static final String TOKEN_THREE = "00000000-0000-0000-0000-000000000003";

    @Before
    public void clearRegistryBeforeTest() {
        ProfileRuntimeBindingRegistry.clearForTest();
    }

    @After
    public void clearRegistryAfterTest() {
        ProfileRuntimeBindingRegistry.clearForTest();
    }

    @Test
    public void reusingWorkerPidForNewBindingInvalidatesPriorTokenAndIdentity() {
        int workerPid = 31001;
        assertTrue(ProfileRuntimeBindingRegistry.begin(
                workerPid, PROCESS_ALPHA, 7, PROCESS_ALPHA, TOKEN_ONE));
        assertTrue(ProfileRuntimeBindingRegistry.matches(
                workerPid, PROCESS_ALPHA, 7, PROCESS_ALPHA, TOKEN_ONE));

        // Same PID and same Clone, but a new Application lifecycle creates a new token.
        assertTrue(ProfileRuntimeBindingRegistry.begin(
                workerPid, PROCESS_ALPHA, 7, PROCESS_ALPHA, TOKEN_TWO));
        assertFalse(ProfileRuntimeBindingRegistry.matches(
                workerPid, PROCESS_ALPHA, 7, PROCESS_ALPHA, TOKEN_ONE));
        assertTrue(ProfileRuntimeBindingRegistry.matches(
                workerPid, PROCESS_ALPHA, 7, PROCESS_ALPHA, TOKEN_TWO));

        // A reused Worker PID bound to another Clone replaces the former composite identity.
        assertTrue(ProfileRuntimeBindingRegistry.begin(
                workerPid, PROCESS_BETA, 8, PROCESS_BETA, TOKEN_THREE));
        assertFalse(ProfileRuntimeBindingRegistry.matches(
                workerPid, PROCESS_ALPHA, 7, PROCESS_ALPHA, TOKEN_TWO));
        assertTrue(ProfileRuntimeBindingRegistry.matches(
                workerPid, PROCESS_BETA, 8, PROCESS_BETA, TOKEN_THREE));
    }

    @Test
    public void multipleWorkerPidsCanBindSeparateProcessesForTheSameClone() {
        int firstPid = 31011;
        int secondPid = 31012;
        assertTrue(ProfileRuntimeBindingRegistry.begin(
                firstPid, PROCESS_ALPHA, 9, PROCESS_ALPHA, TOKEN_ONE));
        assertTrue(ProfileRuntimeBindingRegistry.begin(
                secondPid, PROCESS_ALPHA, 9, PROCESS_ALPHA + ":remote", TOKEN_TWO));

        // Both PIDs remain independently active for this Clone.
        assertTrue(ProfileRuntimeBindingRegistry.matches(
                firstPid, PROCESS_ALPHA, 9, PROCESS_ALPHA, TOKEN_ONE));
        assertTrue(ProfileRuntimeBindingRegistry.matches(
                secondPid, PROCESS_ALPHA, 9, PROCESS_ALPHA + ":remote", TOKEN_TWO));
        // Only the most recently accepted begin-binding is authoritative for the single status row.
        assertFalse(ProfileRuntimeBindingRegistry.matchesLatestForClone(
                firstPid, PROCESS_ALPHA, 9, PROCESS_ALPHA, TOKEN_ONE));
        assertTrue(ProfileRuntimeBindingRegistry.matchesLatestForClone(
                secondPid, PROCESS_ALPHA, 9, PROCESS_ALPHA + ":remote", TOKEN_TWO));
        assertFalse(ProfileRuntimeBindingRegistry.matches(
                secondPid, PROCESS_ALPHA, 9, PROCESS_ALPHA + ":remote", TOKEN_ONE));
        assertFalse(ProfileRuntimeBindingRegistry.matches(
                firstPid, PROCESS_ALPHA, 10, PROCESS_ALPHA, TOKEN_ONE));
        assertFalse(ProfileRuntimeBindingRegistry.matches(
                firstPid, PROCESS_BETA, 9, PROCESS_ALPHA, TOKEN_ONE));
        assertFalse(ProfileRuntimeBindingRegistry.matches(
                firstPid, PROCESS_ALPHA, 9, PROCESS_BETA, TOKEN_ONE));
        assertFalse(ProfileRuntimeBindingRegistry.matches(
                31999, PROCESS_ALPHA, 9, PROCESS_ALPHA, TOKEN_ONE));

        // Rebinding the latest PID to another Clone removes only its old latest pointer.
        // The older PID remains active but is not silently promoted to status authority.
        assertTrue(ProfileRuntimeBindingRegistry.begin(
                secondPid, PROCESS_BETA, 10, PROCESS_BETA, TOKEN_THREE));
        assertTrue(ProfileRuntimeBindingRegistry.matches(
                firstPid, PROCESS_ALPHA, 9, PROCESS_ALPHA, TOKEN_ONE));
        assertFalse(ProfileRuntimeBindingRegistry.matchesLatestForClone(
                firstPid, PROCESS_ALPHA, 9, PROCESS_ALPHA, TOKEN_ONE));
        assertTrue(ProfileRuntimeBindingRegistry.matchesLatestForClone(
                secondPid, PROCESS_BETA, 10, PROCESS_BETA, TOKEN_THREE));
    }

    @Test
    public void bindingSiblingCloneDoesNotChangeOtherClonesLatestAuthority() {
        int alphaPid = 31031;
        int betaPid = 31032;
        assertTrue(ProfileRuntimeBindingRegistry.begin(
                alphaPid, PROCESS_ALPHA, 11, PROCESS_ALPHA, TOKEN_ONE));
        assertTrue(ProfileRuntimeBindingRegistry.begin(
                betaPid, PROCESS_BETA, 11, PROCESS_BETA, TOKEN_TWO));

        assertTrue(ProfileRuntimeBindingRegistry.matchesLatestForClone(
                alphaPid, PROCESS_ALPHA, 11, PROCESS_ALPHA, TOKEN_ONE));
        assertTrue(ProfileRuntimeBindingRegistry.matchesLatestForClone(
                betaPid, PROCESS_BETA, 11, PROCESS_BETA, TOKEN_TWO));
    }

    @Test
    public void invalidPidIdentityAndNonCanonicalTokensAreRejected() {
        assertFalse(ProfileRuntimeBindingRegistry.begin(
                0, PROCESS_ALPHA, 1, PROCESS_ALPHA, TOKEN_ONE));
        assertFalse(ProfileRuntimeBindingRegistry.begin(
                31021, PROCESS_ALPHA, -1, PROCESS_ALPHA, TOKEN_ONE));
        assertFalse(ProfileRuntimeBindingRegistry.begin(
                31021, PROCESS_ALPHA, 1, "", TOKEN_ONE));
        assertFalse(ProfileRuntimeBindingRegistry.begin(
                31021, PROCESS_ALPHA, 1, PROCESS_ALPHA, "not-a-uuid"));
        assertFalse(ProfileRuntimeBindingRegistry.begin(
                31021, PROCESS_ALPHA, 1, PROCESS_ALPHA,
                "00000000-0000-0000-0000-00000000000A"));
        assertFalse(ProfileRuntimeBindingRegistry.isValidBindingToken(null));
    }
}
