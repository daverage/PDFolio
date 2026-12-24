package com.daverage.pdfolio;

import static org.junit.Assert.assertEquals;

import org.junit.Rule;
import org.junit.Test;
import org.junit.rules.TemporaryFolder;

import java.io.File;

public class PrintingTest {
    @Rule public final TemporaryFolder folder = new TemporaryFolder();

    @Test public void jobTitleBecomesASafeFileName() throws Exception {
        File inbox = folder.getRoot();
        File first = Printing.target(inbox, "../Q4: report.pdf");
        assertEquals("Printed.pdf", first.getName());
        assertEquals("Q4  report.pdf", Printing.target(inbox, "Q4: report.pdf").getName());
        assertEquals(inbox, Printing.target(inbox, "a/b").getParentFile());
        first.createNewFile();
        assertEquals("Printed 2.pdf", Printing.target(inbox, null).getName());
    }
}
