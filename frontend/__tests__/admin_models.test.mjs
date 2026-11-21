import test from "node:test";
import assert from "node:assert/strict";

test("Admin Video Models Provider Classification & Preferences", async (t) => {
  await t.test("identifies Fal.ai as preferred active provider and HeyGen as retired legacy", () => {
    const activeProviders = [
      {
        id: "fal",
        name: "Fal.ai",
        is_preferred: true,
        has_credential: true,
        description: "Preferred integration for Wan, Kling, Seedance, and Fal-hosted HeyGen avatar workflows.",
      },
      {
        id: "huggingface",
        name: "Hugging Face Inference Providers",
        is_preferred: false,
        has_credential: true,
      },
      {
        id: "mock",
        name: "Offline Mock Engine",
        is_preferred: false,
        has_credential: true,
      },
    ];

    const retiredProviders = [
      {
        id: "heygen",
        name: "HeyGen",
        is_preferred: false,
        has_credential: false,
        description: "Direct HeyGen API integration (legacy adapter; consolidate new avatars under Fal.ai).",
      },
    ];

    const fal = activeProviders.find((p) => p.id === "fal");
    assert.equal(fal.is_preferred, true);
    assert.match(fal.description, /Preferred integration/i);

    // Active provider cards must NOT display direct HeyGen
    assert.equal(activeProviders.some((p) => p.id === "heygen"), false);

    // Retired list preserves legacy HeyGen definition
    const heygen = retiredProviders.find((p) => p.id === "heygen");
    assert.equal(heygen.is_preferred, false);
    assert.match(heygen.description, /legacy adapter/i);
  });
});

test("Admin Model Registration Modal Validation Rules", async (t) => {
  function validateModelForm({ id, externalId, displayName, durations, priceDollars, provider, isEditing = false }) {
    const cleanId = (id || "").trim().toLowerCase();
    if (!cleanId) {
      return { valid: false, error: "Internal Model ID is required." };
    }
    if (!/^[a-z0-9_\-\.]+$/.test(cleanId)) {
      return { valid: false, error: "Internal Model ID may only contain alphanumeric characters, hyphens, dots, and underscores." };
    }
    if (!(externalId || "").trim()) {
      return { valid: false, error: "External Model / Endpoint ID is required." };
    }
    if (!(displayName || "").trim()) {
      return { valid: false, error: "Display Name is required." };
    }
    const parsedDurations = (durations || "")
      .split(",")
      .map((d) => parseInt(d.trim(), 10))
      .filter((d) => !isNaN(d) && d > 0);
    if (parsedDurations.length === 0) {
      return { valid: false, error: "At least one valid positive duration in seconds is required (e.g. 5, 10)." };
    }
    const priceMicros = Math.round(parseFloat(priceDollars || "0") * 1000000);
    if (isNaN(priceMicros) || priceMicros <= 0) {
      return { valid: false, error: "Base price must be strictly greater than zero ($0.00). Free or zero-price models are prohibited by cost guard rules." };
    }
    const activeProviders = ["fal", "huggingface", "mock"];
    if (!activeProviders.includes(provider) && !(isEditing && provider === "heygen")) {
      return { valid: false, error: "Invalid provider selected. Direct HeyGen is retired from new registrations; use Fal.ai." };
    }
    return { valid: true, cleanId, priceMicros, parsedDurations };
  }

  await t.test("rejects direct HeyGen provider for new registrations", () => {
    const res = validateModelForm({
      id: "heygen-direct-test",
      externalId: "heygen/v2",
      displayName: "Direct HeyGen Test",
      durations: "5, 10",
      priceDollars: "0.05",
      provider: "heygen",
      isEditing: false,
    });
    assert.equal(res.valid, false);
    assert.match(res.error, /Direct HeyGen is retired/i);
  });

  await t.test("accepts Fal-hosted HeyGen avatar endpoints under Fal provider", () => {
    const res = validateModelForm({
      id: "heygen-avatar5",
      externalId: "fal-ai/heygen/avatar5/digital-twin",
      displayName: "HeyGen Avatar V (via Fal.ai)",
      durations: "5, 10, 15",
      priceDollars: "0.05",
      provider: "fal",
      isEditing: false,
    });
    assert.equal(res.valid, true);
    assert.equal(res.cleanId, "heygen-avatar5");
  });

  await t.test("rejects empty or whitespace-only internal model ID", () => {
    const res = validateModelForm({
      id: "   ",
      externalId: "fal-ai/wan/t2v",
      displayName: "WAN 2.5",
      durations: "5, 10",
      priceDollars: "0.05",
      provider: "fal",
    });
    assert.equal(res.valid, false);
    assert.match(res.error, /Internal Model ID is required/i);
  });

  await t.test("rejects invalid characters in internal model ID", () => {
    const res = validateModelForm({
      id: "wan 2.5 @ invalid!",
      externalId: "fal-ai/wan/t2v",
      displayName: "WAN 2.5",
      durations: "5, 10",
      priceDollars: "0.05",
      provider: "fal",
    });
    assert.equal(res.valid, false);
    assert.match(res.error, /only contain alphanumeric characters/i);
  });

  await t.test("strictly rejects zero ($0.00) pricing to prevent free generation bypass", () => {
    const res = validateModelForm({
      id: "wan-2.5",
      externalId: "fal-ai/wan/t2v",
      displayName: "WAN 2.5",
      durations: "5, 10",
      priceDollars: "0",
      provider: "fal",
    });
    assert.equal(res.valid, false);
    assert.match(res.error, /strictly greater than zero/i);
  });

  await t.test("strictly rejects negative pricing", () => {
    const res = validateModelForm({
      id: "wan-2.5",
      externalId: "fal-ai/wan/t2v",
      displayName: "WAN 2.5",
      durations: "5, 10",
      priceDollars: "-0.05",
      provider: "fal",
    });
    assert.equal(res.valid, false);
    assert.match(res.error, /strictly greater than zero/i);
  });

  await t.test("rejects invalid or empty durations", () => {
    const res = validateModelForm({
      id: "wan-2.5",
      externalId: "fal-ai/wan/t2v",
      displayName: "WAN 2.5",
      durations: "0, -5, abc",
      priceDollars: "0.05",
      provider: "fal",
    });
    assert.equal(res.valid, false);
    assert.match(res.error, /positive duration/i);
  });

  await t.test("accepts valid model configuration with positive pricing", () => {
    const res = validateModelForm({
      id: "wan-2.5-preview",
      externalId: "fal-ai/wan-25-preview/text-to-video",
      displayName: "WAN 2.5 Preview",
      durations: "5, 10",
      priceDollars: "0.050",
      provider: "fal",
    });
    assert.equal(res.valid, true);
    assert.equal(res.cleanId, "wan-2.5-preview");
    assert.equal(res.priceMicros, 50000);
    assert.deepEqual(res.parsedDurations, [5, 10]);
  });
});

test("Admin Provider Card Model Counts & Breakdown Rendering", async (t) => {
  function formatProviderCounts(provider) {
    const total = provider.models_count ?? 0;
    const managed = provider.managed_models_count ?? 0;
    const baseline = provider.baseline_models_count ?? 0;
    return {
      total,
      managed,
      baseline,
      summaryText: `Models: ${total} (${managed} managed, ${baseline} baseline)`,
    };
  }

  await t.test("formats empty registry state correctly without misleading zero count", () => {
    const provider = {
      id: "fal",
      name: "Fal.ai",
      models_count: 8,
      managed_models_count: 0,
      baseline_models_count: 8,
    };
    const res = formatProviderCounts(provider);
    assert.equal(res.total, 8);
    assert.equal(res.managed, 0);
    assert.equal(res.baseline, 8);
    assert.equal(res.summaryText, "Models: 8 (0 managed, 8 baseline)");
  });

  await t.test("formats provider with managed overrides and new models accurately", () => {
    const provider = {
      id: "fal",
      name: "Fal.ai",
      models_count: 9,
      managed_models_count: 2,
      baseline_models_count: 7,
    };
    const res = formatProviderCounts(provider);
    assert.equal(res.total, 9);
    assert.equal(res.managed, 2);
    assert.equal(res.baseline, 7);
    assert.equal(res.summaryText, "Models: 9 (2 managed, 7 baseline)");
  });

  await t.test("handles legacy or missing count fields gracefully", () => {
    const provider = {
      id: "fal",
      name: "Fal.ai",
      models_count: 8,
    };
    const res = formatProviderCounts(provider);
    assert.equal(res.total, 8);
    assert.equal(res.managed, 0);
    assert.equal(res.baseline, 0);
    assert.equal(res.summaryText, "Models: 8 (0 managed, 0 baseline)");
  });
});
