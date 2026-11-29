import { expect, test } from "@playwright/test";

test.describe("Wi-Fi Doctor AI End-to-End", () => {
  test("connects to live local-agent and cloud-backend, simulates DNS failure, calls AI, checks history & report", async ({
    page,
  }) => {
    await page.goto("/");

    // Verify both services connect on initial render
    await expect(page.getByText("ONLINE").first()).toBeVisible({ timeout: 10_000 });
    await expect(page.getByText(/Wireless Observability Overview/i)).toBeVisible();

    // Navigate to Diagnostics and trigger DNS Failure simulation via real Python local-agent
    await page.getByRole("button", { name: /^Diagnostics$/i }).click();
    await expect(page.getByText(/Controlled Simulation Mode/i)).toBeVisible();
    await page.getByRole("button", { name: /DNS Failure/i }).click();

    await expect(page.getByText(/SIMULATED: dns_failure/i)).toBeVisible({ timeout: 8_000 });
    await expect(page.getByText(/DNS Resolution Failure/i).first()).toBeVisible();

    // Navigate to AI Assistant and request diagnosis from live Python cloud-backend
    await page.getByRole("button", { name: /AI Assistant/i }).click();
    await page.getByRole("button", { name: /Generate AI Diagnosis/i }).click();
    await expect(page.getByText(/Executive Summary/i)).toBeVisible({ timeout: 10_000 });
    await expect(page.getByText(/Confirmed Observations/i).first()).toBeVisible();

    // Test concept explainer
    await page.getByRole("button", { name: /Why does 2\.4 GHz often have higher jitter/i }).click();
    await expect(page.getByText(/2\.4 GHz band has only three non-overlapping/i)).toBeVisible({
      timeout: 10_000,
    });

    // Verify History separates Simulated Only vs Real Only
    await page.getByRole("button", { name: /^History$/i }).click();
    await page.getByRole("button", { name: /Simulated Only/i }).click();
    await expect(page.getByText(/SIMULATED: dns_failure/i).first()).toBeVisible();

    // Verify Reports page formats via Cloud API
    await page.getByRole("button", { name: /^Reports$/i }).click();
    await page.getByRole("button", { name: /Format via Cloud API/i }).click();
    await expect(page.getByText(/Generated structured report via Cloud Backend/i)).toBeVisible({
      timeout: 10_000,
    });
  });

  test("handles unavailable local agent and corrupted localStorage gracefully", async ({
    page,
  }) => {
    await page.route("**/127.0.0.1:8787/**", (route) => route.abort());
    await page.addInitScript(() => {
      window.localStorage.setItem("wifi_doctor_history_v1", "{corrupted-json");
    });

    await page.goto("/");
    await expect(page.getByText(/Local Windows Diagnostic Agent Unavailable/i)).toBeVisible({
      timeout: 8_000,
    });

    await page.getByRole("button", { name: /^History$/i }).click();
    await expect(
      page.getByText(/Corrupted entries were detected in browser localStorage/i),
    ).toBeVisible();
  });

  test("navigates to Packet Analysis, checks live TShark interfaces, uploads PCAP, and calls AI explanation", async ({
    page,
  }) => {
    await page.goto("/");
    await expect(page.getByText("ONLINE").first()).toBeVisible({ timeout: 10_000 });

    await page.getByRole("button", { name: /Packet Analysis/i }).click();
    await expect(page.getByText(/TShark & Npcap Status/i)).toBeVisible();
    await expect(page.getByText(/TShark 4\./i).first()).toBeVisible({ timeout: 10_000 });

    // Construct a minimal valid PCAP buffer in memory and upload to real local-agent TShark
    const pcapBytes = Buffer.from([
      0xd4, 0xc3, 0xb2, 0xa1, 0x02, 0x00, 0x04, 0x00, 0x00, 0x00, 0x00, 0x00,
      0x00, 0x00, 0x00, 0x00, 0xff, 0xff, 0x00, 0x00, 0x01, 0x00, 0x00, 0x00,
      0x80, 0x1e, 0x55, 0x65, 0x00, 0x00, 0x00, 0x00, 0x2a, 0x00, 0x00, 0x00,
      0x2a, 0x00, 0x00, 0x00,
      0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0x00, 0x11, 0x22, 0x33, 0x44, 0x55,
      0x08, 0x00, 0x45, 0x00, 0x00, 0x1c, 0x00, 0x01, 0x00, 0x00, 0x40, 0x11,
      0x00, 0x00, 0xc0, 0xa8, 0x01, 0x0a, 0x01, 0x01, 0x01, 0x01, 0x14, 0xe9,
      0x00, 0x35, 0x00, 0x08, 0x00, 0x00,
    ]);

    const fileInput = page.locator('input[type="file"]');
    await fileInput.setInputFiles({
      name: "e2e-sample.pcap",
      mimeType: "application/octet-stream",
      buffer: pcapBytes,
    });

    await page.getByRole("button", { name: /Analyse Uploaded PCAP/i }).click();
    await expect(page.getByText(/Analysis: e2e-sample\.pcap/i)).toBeVisible({ timeout: 15_000 });
    await expect(page.getByText(/Packet Diagnostic Findings/i)).toBeVisible();

    await page.getByRole("button", { name: /Explain with AI/i }).click();
    await expect(page.getByText(/Source: Deterministic Fallback/i)).toBeVisible({ timeout: 10_000 });
  });
});
