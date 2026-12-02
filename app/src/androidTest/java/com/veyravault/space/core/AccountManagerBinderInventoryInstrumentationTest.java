package com.veyravault.space.core;

import android.os.Binder;
import android.os.IBinder;
import android.os.Parcel;
import android.os.RemoteException;

import androidx.test.ext.junit.runners.AndroidJUnit4;

import org.junit.Test;
import org.junit.runner.RunWith;

import java.lang.reflect.Method;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertNotNull;
import static org.junit.Assert.assertNotSame;
import static org.junit.Assert.assertTrue;
import static org.junit.Assert.fail;

/**
 * Read-only integration test for the Stage 8.38 AccountManager ID-only AIDL method.
 *
 * The forwarding Binder deliberately has no attached local interface. This forces
 * Stub.asInterface() to create the generated Proxy and exercise AIDL transact/Parcel
 * marshalling against the real registered Engine service without changing that service.
 */
@RunWith(AndroidJUnit4.class)
public class AccountManagerBinderInventoryInstrumentationTest {

    @Test
    public void generatedProxyAndEngineFacadeReturnSameSortedIdOnlyInventory() throws Exception {
        assertNotNull("VaultApp must have initialized the Engine for instrumentation",
                Engine.getCore());

        Class<?> managerClass = Class.forName(
                "top.niunaijun.blackbox.fake.frameworks.BAccountManager");
        Object manager = managerClass.getMethod("get").invoke(null);
        assertNotNull("Engine AccountManager facade is unavailable", manager);

        Object service = managerClass.getMethod("getService").invoke(manager);
        assertNotNull("Engine AccountManager Binder service is unavailable", service);

        Class<?> serviceInterface = Class.forName(
                "top.niunaijun.blackbox.core.system.accounts.IBAccountManagerService");
        assertTrue("AccountManager service does not implement the generated AIDL interface",
                serviceInterface.isInstance(service));

        IBinder realBinder = (IBinder) serviceInterface.getMethod("asBinder").invoke(service);
        assertNotNull("AccountManager service returned a null Binder", realBinder);
        assertTrue("AccountManager service Binder is not alive", realBinder.isBinderAlive());

        Class<?> stubClass = Class.forName(serviceInterface.getName() + "$Stub");
        Method asInterface = stubClass.getMethod("asInterface", IBinder.class);
        Object proxy = asInterface.invoke(null, forceGeneratedProxy(realBinder));
        assertNotNull("Generated AIDL Stub.asInterface returned null", proxy);
        assertNotSame("Test forwarding Binder must force a generated Proxy", service, proxy);
        assertTrue("AIDL call did not use the generated Proxy: " + proxy.getClass().getName(),
                proxy.getClass().getName().endsWith("$Stub$Proxy"));

        Method inventoryMethod = serviceInterface.getMethod("getKnownAccountUserIds");
        Object firstResult = inventoryMethod.invoke(proxy);
        assertTrue("Generated Proxy returned a non-int[] inventory",
                firstResult instanceof int[]);
        int[] firstIds = (int[]) firstResult;
        assertSortedUniqueNonNegative(firstIds);

        Object secondResult = inventoryMethod.invoke(proxy);
        assertTrue("Repeated generated Proxy call returned a non-int[] inventory",
                secondResult instanceof int[]);
        int[] secondIds = (int[]) secondResult;
        assertSortedUniqueNonNegative(secondIds);
        assertTrue("Read-only AccountManager inventory changed during the test",
                Arrays.equals(firstIds, secondIds));

        List<Integer> expected = new ArrayList<Integer>(firstIds.length);
        for (int id : firstIds) {
            expected.add(id);
        }

        List<Integer> engineIds = Engine.getKnownAccountUserIds();
        assertNotNull("VeyraVault Engine facade returned a null inventory", engineIds);
        assertEquals("Engine facade and generated AIDL Proxy inventories differ",
                expected, engineIds);
        assertEquals("Engine facade inventory must be immutable",
                expected, assertImmutable(engineIds));
    }

    private static IBinder forceGeneratedProxy(final IBinder target) {
        return new Binder() {
            @Override
            protected boolean onTransact(
                    int code, Parcel data, Parcel reply, int flags) throws RemoteException {
                return target.transact(code, data, reply, flags);
            }
        };
    }

    private static void assertSortedUniqueNonNegative(int[] ids) {
        assertNotNull("AccountManager ID inventory is null", ids);
        for (int index = 0; index < ids.length; index++) {
            assertTrue("AccountManager inventory contains a negative ID at index " + index,
                    ids[index] >= 0);
            if (index > 0) {
                assertTrue("AccountManager inventory is not strictly ascending at index " + index,
                        ids[index - 1] < ids[index]);
            }
        }
    }

    private static List<Integer> assertImmutable(List<Integer> ids) {
        try {
            ids.add(Integer.valueOf(Integer.MIN_VALUE));
            fail("Engine AccountManager inventory must be immutable");
        } catch (UnsupportedOperationException expected) {
            // Expected: the production facade returns an unmodifiable list.
        }
        return ids;
    }
}
