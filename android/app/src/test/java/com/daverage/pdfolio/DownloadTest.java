package com.daverage.pdfolio;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertTrue;
import static org.junit.Assert.fail;

import java.io.ByteArrayInputStream;
import java.io.File;
import java.io.IOException;

import org.junit.Test;

public class DownloadTest {
    private static final String ABC = "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad";

    private static boolean fetch(File target, String sha256, long limit, boolean cancel) throws IOException {
        return Download.verified(new ByteArrayInputStream("abc".getBytes("US-ASCII")), target, sha256, limit,
            () -> cancel, total -> { });
    }

    @Test public void keepsOnlyTheExpectedFile() throws IOException {
        File target = File.createTempFile("download", ".bin");
        assertTrue(fetch(target, ABC, 3, false));
        assertEquals(3, target.length());
        for (Object[] bad : new Object[][]{{"00", 3L}, {ABC, 2L}}) {
            try {
                fetch(target, (String) bad[0], (Long) bad[1], false);
                fail();
            } catch (IOException expected) {
                assertFalse(target.exists());
            }
        }
        assertFalse(fetch(target, ABC, 3, true));
        assertFalse(target.exists());
    }
}
