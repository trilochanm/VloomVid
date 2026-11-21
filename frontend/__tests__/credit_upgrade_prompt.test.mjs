import { describe, it } from "node:test";
import assert from "node:assert/strict";

describe("Credit Limit Upgrade Prompt & Balance Logic", () => {
  it("calculates shortfall correctly for zero balance", () => {
    const balance = 0;
    const requiredCredits = 50;
    const shortfall = Math.max(0, requiredCredits - balance);
    const isZeroBalance = balance <= 0;
    const title = isZeroBalance
      ? "You're out of credits"
      : "Not enough credits for this video";

    assert.equal(shortfall, 50);
    assert.equal(title, "You're out of credits");
  });

  it("calculates shortfall correctly for partial balance", () => {
    const balance = 15;
    const requiredCredits = 50;
    const shortfall = Math.max(0, requiredCredits - balance);
    const isZeroBalance = balance <= 0;
    const title = isZeroBalance
      ? "You're out of credits"
      : "Not enough credits for this video";

    assert.equal(shortfall, 35);
    assert.equal(title, "Not enough credits for this video");
  });

  it("calculates shortfall as 0 when balance is sufficient", () => {
    const balance = 100;
    const requiredCredits = 50;
    const shortfall = Math.max(0, requiredCredits - balance);
    assert.equal(shortfall, 0);
  });

  it("prevents video generation submission when frontend knows balance is insufficient", async () => {
    let jobCreationRequestSent = false;
    let upgradeModalOpened = false;

    // Simulated component state
    const sessionToken = "mock-jwt-token";
    const isSessionValidated = true;
    const sessionCredits = 10;
    const estimatedCredits = 50;

    const hasInsufficientCredits = Boolean(
      sessionToken &&
        isSessionValidated &&
        sessionCredits !== null &&
        estimatedCredits !== undefined &&
        sessionCredits < estimatedCredits
    );

    assert.equal(hasInsufficientCredits, true);

    // Mock createVideo submit handler logic
    async function handleCreateVideo() {
      if (!sessionToken) {
        return "open_auth";
      }
      if (hasInsufficientCredits) {
        upgradeModalOpened = true;
        return; // Submission halted before network request
      }

      jobCreationRequestSent = true;
    }

    await handleCreateVideo();

    assert.equal(
      jobCreationRequestSent,
      false,
      "No generation network request should be sent when credits are insufficient"
    );
    assert.equal(
      upgradeModalOpened,
      true,
      "Upgrade modal should be opened on insufficient credits"
    );
  });

  it("handles backend 400 Insufficient credits response by opening the upgrade modal", async () => {
    let upgradeModalOpened = false;

    // Simulated submitVideo backend call where backend returns 400 Insufficient credits
    async function mockSubmitVideo() {
      const response = {
        ok: false,
        status: 400,
        detail: "Insufficient credits.",
      };

      if (!response.ok) {
        const errorText = response.detail;
        if (
          errorText.toLowerCase().includes("insufficient credit") ||
          (response.status === 400 && errorText.toLowerCase().includes("credit"))
        ) {
          upgradeModalOpened = true;
        }
        throw new Error(errorText);
      }
    }

    await assert.rejects(async () => {
      await mockSubmitVideo();
    }, /Insufficient credits/);

    assert.equal(
      upgradeModalOpened,
      true,
      "Backend insufficient credits response must trigger the upgrade modal"
    );
  });

  it("allows dismissible low-balance reminder when balance is low but sufficient", () => {
    const sessionToken = "token-123";
    const isSessionValidated = true;
    const sessionCredits = 10;
    const estimatedCredits = 5;
    let lowBalanceDismissed = false;

    const hasInsufficientCredits = Boolean(
      sessionToken &&
        isSessionValidated &&
        sessionCredits !== null &&
        estimatedCredits !== undefined &&
        sessionCredits < estimatedCredits
    );

    function computeIsLowBalance(dismissed) {
      return Boolean(
        sessionToken &&
          isSessionValidated &&
          sessionCredits !== null &&
          sessionCredits > 0 &&
          sessionCredits <= 15 &&
          !hasInsufficientCredits &&
          !dismissed
      );
    }

    assert.equal(hasInsufficientCredits, false);
    assert.equal(computeIsLowBalance(lowBalanceDismissed), true);

    // User clicks dismiss
    lowBalanceDismissed = true;
    assert.equal(computeIsLowBalance(lowBalanceDismissed), false);
  });

  it("handles plan-navigation action and modal dismissal callbacks", () => {
    let modalOpen = true;
    let navigatedToPlans = false;

    function handleViewPlans() {
      navigatedToPlans = true;
      modalOpen = false;
    }

    function handleClose() {
      modalOpen = false;
    }

    // Test primary action (View Plans)
    handleViewPlans();
    assert.equal(navigatedToPlans, true);
    assert.equal(modalOpen, false);

    // Reset and test secondary action (Not now)
    modalOpen = true;
    handleClose();
    assert.equal(modalOpen, false);
  });
});
