import test from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";
import { readFileSync } from "node:fs";
import { runInNewContext } from "node:vm";
import { fileURLToPath } from "node:url";

const require = createRequire(import.meta.url);
const ts = require("typescript");
const helperPath = new URL("../app/dashboard/planPricing.ts", import.meta.url);
const compiledHelper = ts.transpileModule(
  readFileSync(fileURLToPath(helperPath), "utf8"),
  {
    compilerOptions: {
      module: ts.ModuleKind.CommonJS,
      target: ts.ScriptTarget.ES2020,
    },
  },
).outputText;
const helperModule = { exports: {} };
runInNewContext(compiledHelper, {
  exports: helperModule.exports,
  module: helperModule,
});
const {
  convertPlanAmountForCurrency,
  fetchPlanCatalog,
  formatPlanPrice,
  parsePlanCatalog,
  resolvePlanPricing,
} = helperModule.exports;
const rootPage = readFileSync(
  fileURLToPath(new URL("../app/page.tsx", import.meta.url)),
  "utf8",
);
const dashboardPage = readFileSync(
  fileURLToPath(new URL("../app/dashboard/page.tsx", import.meta.url)),
  "utf8",
);

const starter = {
  id: "starter",
  name: "Starter",
  monthly_credits: 499,
  price_cents: 499,
  price_usd: 4.99,
  prices: [
    {
      billing_interval: "monthly",
      amount_cents: 499,
      currency: "USD",
      monthly_credit_release: 499,
      is_active: true,
    },
    {
      billing_interval: "annual",
      amount_cents: 4790,
      currency: "USD",
      monthly_credit_release: 499,
      is_active: true,
    },
  ],
};

test("resolves monthly and annual catalog pricing", () => {
  assert.deepEqual(
    { ...resolvePlanPricing(starter, "monthly") },
    {
      amount_cents: 499,
      currency: "USD",
      monthly_credit_release: 499,
      annual_credit_total: null,
      introductory_credits: null,
      billing_interval: "monthly",
      is_free: false,
    },
  );
  assert.deepEqual(
    { ...resolvePlanPricing(starter, "annual") },
    {
      amount_cents: 4790,
      currency: "USD",
      monthly_credit_release: 499,
      annual_credit_total: 5988,
      introductory_credits: null,
      billing_interval: "annual",
      is_free: false,
    },
  );
});

test("formats the approved Starter, Creator, and Pro price and release values", () => {
  const plans = [
    {
      name: "Starter",
      monthly: [499, 499],
      annual: [4790, 499],
      annualTotal: 5988,
    },
    {
      name: "Creator",
      monthly: [1099, 1099],
      annual: [10550, 1099],
      annualTotal: 13188,
    },
    {
      name: "Pro",
      monthly: [1999, 1999],
      annual: [19190, 1999],
      annualTotal: 23988,
    },
  ];

  for (const plan of plans) {
    assert.equal(
      formatPlanPrice(plan.monthly[0], "USD"),
      `$${(plan.monthly[0] / 100).toFixed(2)}`,
      `${plan.name} monthly price`,
    );
    assert.equal(
      formatPlanPrice(plan.annual[0], "USD"),
      `$${(plan.annual[0] / 100).toFixed(2)}`,
      `${plan.name} annual price`,
    );
    const planItem = {
      ...starter,
      name: plan.name,
      prices: [
        {
          billing_interval: "monthly",
          amount_cents: plan.monthly[0],
          currency: "USD",
          monthly_credit_release: plan.monthly[1],
        },
        {
          billing_interval: "annual",
          amount_cents: plan.annual[0],
          currency: "USD",
          monthly_credit_release: plan.annual[1],
        },
      ],
    };
    const monthlyResolved = resolvePlanPricing(planItem, "monthly");
    const annualResolved = resolvePlanPricing(planItem, "annual");

    assert.equal(monthlyResolved.monthly_credit_release, plan.monthly[1]);
    assert.equal(monthlyResolved.annual_credit_total, null);
    assert.equal(annualResolved.monthly_credit_release, plan.annual[1]);
    assert.equal(annualResolved.annual_credit_total, plan.annualTotal);
  }
});

test("falls back to legacy monthly fields but never derives annual pricing", () => {
  const legacyPlan = {
    id: "legacy",
    name: "Legacy",
    monthly_credits: 250,
    price_cents: 750,
    price_usd: 7.5,
  };

  assert.deepEqual(
    { ...resolvePlanPricing(legacyPlan, "monthly") },
    {
      amount_cents: 750,
      currency: "USD",
      monthly_credit_release: 250,
      annual_credit_total: null,
      introductory_credits: null,
      billing_interval: "monthly",
      is_free: false,
    },
  );
  assert.equal(
    resolvePlanPricing(legacyPlan, "annual").amount_cents,
    null,
  );
  assert.equal(
    resolvePlanPricing(legacyPlan, "annual").monthly_credit_release,
    null,
  );
  assert.equal(
    resolvePlanPricing(legacyPlan, "annual").annual_credit_total,
    null,
  );
});

test("keeps Free introductory credits separate from monthly releases and annual pricing", () => {
  const freePlan = {
    id: "free",
    name: "Free",
    monthly_credits: 100,
    price_cents: 0,
    price_usd: 0,
  };

  assert.deepEqual(
    { ...resolvePlanPricing(freePlan, "annual") },
    {
      amount_cents: 0,
      currency: "USD",
      monthly_credit_release: null,
      annual_credit_total: null,
      introductory_credits: 100,
      billing_interval: "monthly",
      is_free: true,
    },
  );
  assert.equal(
    resolvePlanPricing(freePlan, "monthly").amount_cents,
    0,
  );
  assert.equal(
    resolvePlanPricing(freePlan, "annual").billing_interval,
    "monthly",
  );
});

test("does not use legacy monthly fields when a prices array is present but unusable", () => {
  const legacyFields = {
    id: "legacy",
    name: "Legacy",
    monthly_credits: 250,
    price_cents: 750,
    price_usd: 7.5,
  };
  const unavailable = (prices) =>
    resolvePlanPricing({ ...legacyFields, prices }, "monthly");

  assert.equal(unavailable([]).amount_cents, null);
  assert.equal(
    unavailable([
      {
        billing_interval: "monthly",
        amount_cents: 750,
        currency: "USD",
        monthly_credit_release: 250,
        is_active: false,
      },
    ]).amount_cents,
    null,
  );
  assert.equal(unavailable([{ billing_interval: "annual" }]).amount_cents, null);
  assert.equal(
    resolvePlanPricing(legacyFields, "monthly").amount_cents,
    750,
  );
});

test("parses and preserves plans returned by the backend catalog", () => {
  const catalog = [
    { ...starter, name: "Free", price_cents: 0, price_usd: 0, monthly_credits: 100, prices: [] },
    starter,
    {
      ...starter,
      id: "creator",
      name: "Creator",
      monthly_credits: 1099,
      price_cents: 1099,
      price_usd: 10.99,
      prices: [
        {
          billing_interval: "monthly",
          amount_cents: 1099,
          currency: "USD",
          monthly_credit_release: 1099,
        },
        {
          billing_interval: "annual",
          amount_cents: 10550,
          currency: "USD",
          monthly_credit_release: 1099,
        },
      ],
    },
    {
      ...starter,
      id: "pro",
      name: "Pro",
      monthly_credits: 1999,
      price_cents: 1999,
      price_usd: 19.99,
      prices: [
        {
          billing_interval: "monthly",
          amount_cents: 1999,
          currency: "USD",
          monthly_credit_release: 1999,
        },
        {
          billing_interval: "annual",
          amount_cents: 19190,
          currency: "USD",
          monthly_credit_release: 1999,
        },
      ],
    },
  ];

  assert.deepEqual(
    parsePlanCatalog(catalog).map((plan) => plan.name),
    ["Free", "Starter", "Creator", "Pro"],
  );
  assert.throws(() => parsePlanCatalog({ plans: catalog }), /catalog response is invalid/);
});

test("fetches plans from the public catalog and surfaces API failures", async () => {
  let request;
  const responsePlans = [
    { ...starter, name: "Free", price_cents: 0, price_usd: 0, monthly_credits: 100, prices: [] },
    starter,
  ];
  const plans = await fetchPlanCatalog(async (input, options) => {
    request = { input, options };
    return {
      ok: true,
      json: async () => responsePlans,
    };
  });

  assert.equal(request.input, "/api/v1/plans");
  assert.equal(request.options.cache, "no-store");
  assert.deepEqual(plans.map((plan) => plan.name), ["Free", "Starter"]);
  await assert.rejects(
    fetchPlanCatalog(async () => ({ ok: false, json: async () => [] })),
    /Failed to load available plans/,
  );
  await assert.rejects(
    fetchPlanCatalog(async () => ({ ok: true, json: async () => null })),
    /catalog response is invalid/,
  );
});

test("root billing uses the backend catalog and shared interval resolver", () => {
  assert.match(rootPage, /fetchPlanCatalog\(fetch, signal\)/);
  assert.match(rootPage, /plans\.map\(\(plan\)/);
  assert.match(rootPage, /resolvePlanPricing\(plan, billingInterval\)/);
  assert.match(rootPage, /Loading plans/);
  assert.match(rootPage, /No plans are currently available/);
  assert.match(rootPage, /setPlansError/);
  assert.match(rootPage, /Credits are released monthly – same amount as the monthly plan\./);
  assert.doesNotMatch(rootPage, /₹|1,499|4,999|20,000|3,000/);
});

test("sidebar shows no invented allowance or subscription status", () => {
  assert.match(rootPage, /Credit Balance/);
  assert.doesNotMatch(rootPage, /5,000|5000|Active Plan|Current Plan/);
});

test("dashboard Free plan uses introductory credits, not recurring releases", () => {
  assert.match(dashboardPage, /introductory credits/i);
  assert.match(dashboardPage, /No recurring monthly\s+allowance or annual paid option/);
  assert.doesNotMatch(dashboardPage, /pricing\.is_free \|\| billingInterval/);
});

test("annual pricing cards display total annual credits, monthly release, and non-rollover note without hardcoding totals", () => {
  for (const [label, source] of [
    ["root page", rootPage],
    ["dashboard page", dashboardPage],
  ]) {
    assert.match(source, /pricing\.annual_credit_total\.toLocaleString\(\)/, `${label} uses shared annual_credit_total`);
    assert.match(source, /credits \/ year/, `${label} renders credits / year`);
    assert.match(source, /credits released monthly/, `${label} renders credits released monthly`);
    assert.match(source, /Unused monthly credits do not roll over\./, `${label} renders non-rollover note`);
    assert.doesNotMatch(source, /5,988|13,188|23,988/, `${label} does not hardcode annual credit totals`);
  }
});

test("converts USD catalog prices into whole-rupee INR paise matching server ROUND_HALF_UP", () => {
  assert.deepEqual(
    { ...convertPlanAmountForCurrency(499, "USD", "USD", 86) },
    { amountSubunits: 499, currency: "USD" },
  );
  assert.deepEqual(
    { ...convertPlanAmountForCurrency(499, "USD", "INR", 86) },
    { amountSubunits: 42900, currency: "INR" },
  );
  assert.deepEqual(
    { ...convertPlanAmountForCurrency(1099, "USD", "INR", 86) },
    { amountSubunits: 94500, currency: "INR" },
  );
  assert.deepEqual(
    { ...convertPlanAmountForCurrency(1999, "USD", "INR", 86) },
    { amountSubunits: 171900, currency: "INR" },
  );
});
