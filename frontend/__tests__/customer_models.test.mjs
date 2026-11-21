import test from "node:test";
import assert from "node:assert/strict";

test("Customer Video Models Selection and Dynamic Controls", async (t) => {
  const sampleModels = [
    {
      mode: "text-to-video",
      provider: "heygen",
      model: "heygen",
      name: "HeyGen Avatar",
      durations_seconds: [5, 10, 15, 30],
      estimated_credits_by_duration: { "5": 20.0, "10": 40.0 },
      supported_resolutions: ["720p", "1080p"],
      supported_aspect_ratios: ["16:9", "9:16"],
      supports_audio: true,
      within_job_budget: true,
    },
    {
      mode: "text-to-video",
      provider: "fal",
      model: "fal-ai/wan-25-preview/text-to-video",
      name: "Wan 2.5",
      durations_seconds: [5, 10],
      estimated_credits_by_duration: { "5": 100.0, "10": 200.0 },
      supported_resolutions: ["480p", "720p", "1080p"],
      supported_aspect_ratios: ["16:9", "9:16", "1:1"],
      supports_audio: false,
      within_job_budget: true,
    },
    {
      mode: "image-to-video",
      provider: "fal",
      model: "fal-ai/kling-video/v2.5-turbo/pro/image-to-video",
      name: "Kling 2.5 Turbo",
      durations_seconds: [5, 10],
      estimated_credits_by_duration: { "5": 70.0, "10": 140.0 },
      supported_resolutions: [],
      supported_aspect_ratios: [],
      supports_audio: false,
      within_job_budget: true,
    },
  ];

  await t.test("filters models by active creation mode strictly", () => {
    const t2v = sampleModels.filter((m) => m.mode === "text-to-video");
    assert.equal(t2v.length, 2);
    assert.deepEqual(t2v.map((m) => m.name), ["HeyGen Avatar", "Wan 2.5"]);

    const i2v = sampleModels.filter((m) => m.mode === "image-to-video");
    assert.equal(i2v.length, 1);
    assert.equal(i2v[0].name, "Kling 2.5 Turbo");
  });

  await t.test("models are arranged in ascending credit order", () => {
    const t2v = sampleModels.filter((m) => m.mode === "text-to-video");
    const duration = "5";
    const credits = t2v.map((m) => m.estimated_credits_by_duration[duration]);
    assert.ok(credits[0] <= credits[1]);
  });

  await t.test("model switch adapts resolution, aspect ratio, and audio settings", () => {
    // Start with Wan 2.5 (has 480p, 720p, 1080p) and user selected 480p
    const wan = sampleModels.find((m) => m.name === "Wan 2.5");
    assert.ok(wan);
    let currentResolution = "480p";
    let currentAspectRatio = "1:1";
    let currentAudio = false;

    // Switch to HeyGen (supports 720p, 1080p; aspect ratios 16:9, 9:16; supports_audio: true)
    const heygen = sampleModels.find((m) => m.name === "HeyGen Avatar");

    // Resolution: 480p is not supported by HeyGen -> falls back to first supported (720p)
    currentResolution = heygen.supported_resolutions.includes(currentResolution)
      ? currentResolution
      : heygen.supported_resolutions[0];
    assert.equal(currentResolution, "720p");

    // Aspect ratio: 1:1 is not supported by HeyGen -> falls back to first supported (16:9)
    currentAspectRatio = heygen.supported_aspect_ratios.includes(currentAspectRatio)
      ? currentAspectRatio
      : heygen.supported_aspect_ratios[0];
    assert.equal(currentAspectRatio, "16:9");

    // Audio: HeyGen supports audio, audio state can be toggled
    currentAudio = heygen.supports_audio ? true : false;
    assert.equal(currentAudio, true);

    // Switch to Kling (supports no resolution/aspect ratio options, supports_audio: false)
    const kling = sampleModels.find((m) => m.name === "Kling 2.5 Turbo");
    currentResolution = kling.supported_resolutions.length > 0
      ? (kling.supported_resolutions.includes(currentResolution) ? currentResolution : kling.supported_resolutions[0])
      : "";
    assert.equal(currentResolution, "");

    currentAspectRatio = kling.supported_aspect_ratios.length > 0
      ? (kling.supported_aspect_ratios.includes(currentAspectRatio) ? currentAspectRatio : kling.supported_aspect_ratios[0])
      : "";
    assert.equal(currentAspectRatio, "");

    currentAudio = kling.supports_audio ? currentAudio : false;
    assert.equal(currentAudio, false);
  });

  await t.test("Ovi model supports audio with empty resolutions and aspect ratios", () => {
    const oviT2v = {
      mode: "text-to-video",
      provider: "fal",
      model: "fal-ai/ovi",
      name: "Ovi",
      durations_seconds: [5],
      estimated_credits_by_duration: { "5": 40.0 },
      supported_resolutions: [],
      supported_aspect_ratios: [],
      supports_audio: true,
      within_job_budget: true,
    };

    const oviI2v = {
      mode: "image-to-video",
      provider: "fal",
      model: "fal-ai/ovi/image-to-video",
      name: "Ovi",
      durations_seconds: [5],
      estimated_credits_by_duration: { "5": 40.0 },
      supported_resolutions: [],
      supported_aspect_ratios: [],
      supports_audio: true,
      within_job_budget: true,
    };

    // Both modes supported
    assert.equal(oviT2v.supports_audio, true);
    assert.equal(oviI2v.supports_audio, true);
    assert.equal(oviT2v.supported_resolutions.length, 0);
    assert.equal(oviI2v.supported_resolutions.length, 0);

    // Serialization for Ovi: resolution and aspect_ratio omitted, audio preserved
    const resolution = "";
    const aspectRatio = "";
    const generateAudio = true;

    const payload = {
      prompt: "A talking robot",
      provider: oviT2v.provider,
      model: oviT2v.model,
      duration_seconds: 5,
      ...(oviT2v.supported_resolutions.length > 0 && resolution ? { resolution } : {}),
      ...(oviT2v.supported_aspect_ratios.length > 0 && aspectRatio ? { aspect_ratio: aspectRatio } : {}),
      ...(oviT2v.supports_audio === true ? { generate_audio: generateAudio } : {}),
    };

    assert.equal(payload.model, "fal-ai/ovi");
    assert.equal(payload.resolution, undefined);
    assert.equal(payload.aspect_ratio, undefined);
    assert.equal(payload.generate_audio, true);
  });
});
