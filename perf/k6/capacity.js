import http from "k6/http";
import exec from "k6/execution";
import { check, fail, sleep } from "k6";
import { SharedArray } from "k6/data";
import { Counter, Gauge, Rate, Trend } from "k6/metrics";

const mode = (__ENV.MODE || "smoke").toLowerCase();
const baseUrl = (__ENV.BASE_URL || "").replace(/\/$/, "");
const targetVus = numberEnv("VUS", mode === "soak" ? 100 : 10, 1, 10000);
const holdMinutes = numberEnv("HOLD_MIN", mode === "soak" ? 120 : 5, 1, 1440);
const arrivalOperationsPerSecond = numberEnv("RATE_OPERATIONS_PER_SECOND", 10, 1, 100000);
const arrivalMinutes = numberEnv("ARRIVAL_MIN", 10, 1, 1440);
const arrivalPreallocatedVus = numberEnv("PREALLOCATED_VUS", Math.max(10, targetVus), 1, 10000);
const arrivalMaxVus = numberEnv(
  "MAX_VUS",
  Math.max(arrivalPreallocatedVus, targetVus * 2),
  arrivalPreallocatedVus,
  20000,
);
const requestTimeoutSeconds = numberEnv("REQUEST_TIMEOUT_SECONDS", 10, 1, 120);
const thinkMinSeconds = numberEnv("THINK_MIN_SECONDS", 3, 0, 300);
const thinkMaxSeconds = numberEnv("THINK_MAX_SECONDS", 8, thinkMinSeconds, 300);
const refreshMinMinutes = numberEnv("REFRESH_MIN_MINUTES", 8, 1, 120);
const refreshMaxMinutes = numberEnv(
  "REFRESH_MAX_MINUTES",
  12,
  refreshMinMinutes,
  180,
);
const loginRatePerMinute = numberEnv("LOGIN_RATE_PER_MINUTE", 6, 1, 60);
const loginDurationMinutes = numberEnv("LOGIN_DURATION_MIN", 5, 1, 60);
const uploadRatePerMinute = numberEnv("UPLOAD_RATE_PER_MINUTE", 4, 1, 120);
const uploadDurationMinutes = numberEnv("UPLOAD_DURATION_MIN", 5, 1, 60);
const uploadPreallocatedVus = numberEnv("UPLOAD_PREALLOCATED_VUS", 2, 1, 100);
const uploadMaxVus = numberEnv("UPLOAD_MAX_VUS", 4, uploadPreallocatedVus, 100);
const businessYear = numberEnv("BUSINESS_YEAR", new Date().getUTCFullYear(), 2000, 2100);
const enableMutations = __ENV.ENABLE_MUTATIONS === "yes";
const enableUploads = __ENV.ENABLE_UPLOADS === "yes";
const enableLogin = __ENV.ENABLE_LOGIN === "yes";
// k6 resolves open() paths relative to this script, not the shell working directory.
const accountsFile = __ENV.ACCOUNTS_FILE || "./accounts.json";
const loginCodesFile = __ENV.LOGIN_CODES_FILE || "./login-codes.json";

const accounts = new SharedArray("capacity-test-accounts", () => {
  const parsed = JSON.parse(open(accountsFile));
  return Array.isArray(parsed) ? parsed : parsed.accounts;
});
const loginCodes = enableLogin
  ? new SharedArray("capacity-test-login-codes", () => {
      const parsed = JSON.parse(open(loginCodesFile));
      return Array.isArray(parsed) ? parsed : parsed.codes;
    })
  : [];
const upload1MiB = enableUploads ? open(__ENV.UPLOAD_1M_PATH, "b") : null;
const upload5MiB = enableUploads ? open(__ENV.UPLOAD_5M_PATH, "b") : null;

const endpointDuration = new Trend("endpoint_duration", true);
const coreReadDuration = new Trend("core_read_duration", true);
const coreWriteDuration = new Trend("core_write_duration", true);
const loginDuration = new Trend("login_duration", true);
const uploadDuration = new Trend("upload_duration", true);
const effectiveRequestDuration = new Trend("effective_request_duration", true);
const measuredRequestDuration = new Trend("measured_request_duration", true);
const measuredEffectiveRequestDuration = new Trend("measured_effective_request_duration", true);
const operationDuration = new Trend("operation_duration", true);
const batchWidth = new Trend("request_batch_width");
const effectiveRequests = new Counter("effective_requests");
const measuredRequests = new Counter("measured_requests");
const measuredEffectiveRequests = new Counter("measured_effective_requests");
const http4xx = new Counter("http_4xx");
const http5xx = new Counter("http_5xx");
const rateLimited = new Counter("rate_limited_requests");
const timedOut = new Counter("timed_out_requests");
const businessFailures = new Counter("business_failures");
const serverErrorRate = new Rate("server_error_rate");
const timeoutRate = new Rate("timeout_rate");
const rateLimitedRate = new Rate("rate_limited_rate");
const businessFailureRate = new Rate("business_failure_rate");
const effectiveSuccessRate = new Rate("effective_success_rate");
const configuredOperationRate = new Gauge("configured_operation_rate");

const operationWeights = Object.freeze({
  staff_home: 30,
  building_query: 25,
  detail: 20,
  statistics: 15,
  building_write: 8,
  upload: 2,
});

export const options = {
  scenarios: buildScenarios(),
  summaryTrendStats: ["avg", "med", "p(95)", "p(99)", "max"],
  systemTags: ["status", "method", "name", "scenario", "group"],
  thresholds: {
    core_read_duration: ["p(95)<1000", "p(99)<1000"],
    core_write_duration: ["p(95)<800", "p(99)<1500"],
    server_error_rate: ["rate<0.01"],
    timeout_rate: ["rate<0.001"],
    effective_success_rate: ["rate>0.99"],
    login_duration: ["p(95)<1000", "p(99)<2000"],
    "upload_duration{size:1mib}": ["p(95)<2000", "p(99)<4000"],
  },
};

let vuState;

export function setup() {
  const gateErrors = validateSafetyGate();
  const accountErrors = validateTestData();
  if (gateErrors.length || accountErrors.length) {
    throw new Error(
      `capacity test blocked before network traffic:\n${[...gateErrors, ...accountErrors]
        .map((item) => `- ${item}`)
        .join("\n")}`,
    );
  }

  const counts = roleCounts();
  console.log(
    JSON.stringify({
      event: "capacity_test_ready",
      mode,
      target_label: __ENV.TARGET_LABEL,
      test_version: __ENV.TEST_VERSION,
      data_scale: __ENV.DATA_SCALE_LABEL,
      account_count: participatingAccounts().length,
      role_counts: counts,
      role_percent: rolePercentages(counts),
    }),
  );
  return { ready: true };
}

export function smoke() {
  const state = stateForVu();
  const loginEntry = loginCodes[0];
  const loginResult = loginWithCode(loginCodeValue(loginEntry), state.user_id);
  if (!loginResult.ok) fail("smoke login failed");
  state.access_token = loginResult.body.data.access_token;
  state.refresh_token = loginResult.body.data.refresh_token;

  bindScope(state);
  refreshSession(state, true);
  staffHome(state);
  buildingQuery(state, true);
  details(state, true);
  statistics(state);
  updateBuilding(state, true);
  uploadFixture(state, "avatar", "1mib", true);
  uploadFixture(state, "community_logo", "5mib", true);
}

export function mixedUser() {
  runBusinessOperation(stateForVu());
  sleep(randomBetween(thinkMinSeconds, thinkMaxSeconds));
}

export function arrivalUser() {
  configuredOperationRate.add(arrivalOperationsPerSecond, { scenario: "fixed_arrival_rate" });
  runBusinessOperation(stateForVu());
}

export function recoveryObserver() {
  sleep(180);
}

export function loginProbe() {
  const index = Number(exec.scenario.iterationInTest);
  if (index >= loginCodes.length) {
    exec.test.abort(`login code pool exhausted at iteration ${index}`);
  }
  const entry = loginCodes[index];
  const expectedUserId = typeof entry === "object" ? entry.user_id : undefined;
  loginWithCode(loginCodeValue(entry), expectedUserId);
}

export function uploadProbe() {
  const state = stateForVu();
  const sequence = Number(exec.scenario.iterationInTest) % 4;
  const target = sequence < 2 ? "avatar" : "community_logo";
  const size = sequence % 2 === 0 ? "1mib" : "5mib";
  uploadFixture(state, target, size, sequence === 3);
}

function buildScenarios() {
  if (mode === "smoke") {
    return {
      smoke: {
        executor: "per-vu-iterations",
        exec: "smoke",
        vus: 1,
        iterations: 1,
        maxDuration: "15m",
      },
    };
  }
  if (mode === "capacity" || mode === "soak") {
    return {
      mixed_business: {
        executor: "ramping-vus",
        exec: "mixedUser",
        startVUs: 0,
        stages: [
          { duration: "2m", target: targetVus },
          { duration: `${holdMinutes}m`, target: targetVus },
          { duration: "15s", target: 0 },
        ],
        gracefulRampDown: "30s",
        gracefulStop: "30s",
      },
      recovery_observation: {
        executor: "per-vu-iterations",
        exec: "recoveryObserver",
        startTime: `${holdMinutes + 2}m45s`,
        vus: 1,
        iterations: 1,
        maxDuration: "3m15s",
        gracefulStop: "5s",
      },
    };
  }
  if (mode === "arrival") {
    return {
      fixed_arrival_rate: {
        executor: "constant-arrival-rate",
        exec: "arrivalUser",
        rate: arrivalOperationsPerSecond,
        timeUnit: "1s",
        duration: `${arrivalMinutes}m`,
        preAllocatedVUs: arrivalPreallocatedVus,
        maxVUs: arrivalMaxVus,
        gracefulStop: "30s",
      },
    };
  }
  if (mode === "login") {
    return {
      login_rate_limited_probe: {
        executor: "constant-arrival-rate",
        exec: "loginProbe",
        rate: loginRatePerMinute,
        timeUnit: "1m",
        duration: `${loginDurationMinutes}m`,
        preAllocatedVUs: 1,
        maxVUs: 3,
        gracefulStop: "30s",
      },
    };
  }
  if (mode === "upload") {
    return {
      upload_rate_limited_probe: {
        executor: "constant-arrival-rate",
        exec: "uploadProbe",
        rate: uploadRatePerMinute,
        timeUnit: "1m",
        duration: `${uploadDurationMinutes}m`,
        preAllocatedVUs: uploadPreallocatedVus,
        maxVUs: uploadMaxVus,
        gracefulStop: "1m",
      },
    };
  }
  throw new Error(`unsupported MODE=${mode}`);
}

function validateSafetyGate() {
  const required = {
    TARGET_CONFIRMED: "isolated-approved",
    LOAD_GENERATOR_SEPARATE: "yes",
    DEPLOYMENT_VERIFIED: "yes",
    MONITORING_CONFIRMED: "yes",
    TEST_DATA_CONFIRMED: "yes",
    MOCK_SERVICES_CONFIRMED: "yes",
    NO_REAL_SIDE_EFFECTS_CONFIRMED: "yes",
  };
  const errors = [];
  for (const [name, expected] of Object.entries(required)) {
    if (__ENV[name] !== expected) errors.push(`${name} must equal ${expected}`);
  }
  if (!/^https?:\/\//.test(baseUrl) || !baseUrl.endsWith("/api/v1")) {
    errors.push("BASE_URL must be an approved absolute URL ending in /api/v1");
  }
  if (!__ENV.TARGET_LABEL) errors.push("TARGET_LABEL is required (non-secret environment label)");
  if (!__ENV.TEST_VERSION) errors.push("TEST_VERSION is required (image digest/release identifier)");
  if (!__ENV.DATA_SCALE_LABEL) errors.push("DATA_SCALE_LABEL is required");
  if (mode === "smoke" && (!enableLogin || !enableMutations || !enableUploads)) {
    errors.push("smoke requires ENABLE_LOGIN=yes, ENABLE_MUTATIONS=yes and ENABLE_UPLOADS=yes");
  }
  if (mode === "login" && !enableLogin) errors.push("login mode requires ENABLE_LOGIN=yes");
  if (mode === "upload" && !enableUploads) errors.push("upload mode requires ENABLE_UPLOADS=yes");
  if (["capacity", "soak", "arrival"].includes(mode) && (!enableMutations || !enableUploads)) {
    errors.push(`${mode} requires ENABLE_MUTATIONS=yes and ENABLE_UPLOADS=yes for the required mixed model`);
  }
  if (enableLogin && (!__ENV.PRIVACY_POLICY_VERSION || !__ENV.SERVICE_TERMS_VERSION)) {
    errors.push("privacy and service-terms versions are required when login is enabled");
  }
  return errors;
}

function validateTestData() {
  const errors = [];
  if (!Array.isArray(accounts) || accounts.length < requiredAccountCount()) {
    errors.push(`at least ${requiredAccountCount()} isolated accounts are required`);
    return errors;
  }
  const participants = participatingAccounts();
  const requiredFields = ["user_id", "role", "access_token", "refresh_token"];
  participants.forEach((account, index) => {
    for (const field of requiredFields) {
      if (isMissingOrPlaceholder(account[field])) {
        errors.push(`accounts[${index}].${field} is missing or still a placeholder`);
      }
    }
    if (!["staff", "resident"].includes(account.role)) {
      errors.push(`accounts[${index}].role must be staff or resident`);
    }
    if (account.role === "staff") {
      for (const field of [
        "tenant_id",
        "community_id",
        "building_id",
        "building_name",
        "building_version",
        "room_id",
      ]) {
        if (isMissingOrPlaceholder(account[field])) {
          errors.push(`staff accounts[${index}].${field} is missing or a placeholder`);
        }
      }
      if (!Array.isArray(account.unit_ids) || account.unit_ids.length === 0) {
        errors.push(`staff accounts[${index}].unit_ids must contain at least one test unit`);
      }
    }
  });
  requireUnique(participants, "user_id", errors, "participating account user_id values");
  requireUnique(participants, "access_token", errors, "participating access tokens");
  requireUnique(participants, "refresh_token", errors, "participating refresh tokens");
  requireUnique(
    participants.filter((account) => account.role === "staff"),
    "building_id",
    errors,
    "staff write building_id values",
  );
  if (mode === "smoke" && participants[0]?.role !== "staff") {
    errors.push("smoke account must have role=staff");
  }
  if (
    mode === "upload" &&
    participants.some(
      (account) =>
        account.role !== "staff" ||
        !account.can_upload_community_logo ||
        isMissingOrPlaceholder(account.community_id),
    )
  ) {
    errors.push("every upload probe account must be authorized for avatar and community-logo uploads");
  }
  if (enableLogin && (!Array.isArray(loginCodes) || loginCodes.length < requiredLoginCodes())) {
    errors.push(`at least ${requiredLoginCodes()} unique mock login codes are required`);
  } else if (enableLogin) {
    const requiredCodes = loginCodes.slice(0, requiredLoginCodes()).map(loginCodeValue);
    if (requiredCodes.some(isMissingOrPlaceholder)) {
      errors.push("mock login codes must not be empty or placeholders");
    }
    if (new Set(requiredCodes).size !== requiredCodes.length) {
      errors.push("mock login codes must be unique for every scheduled login");
    }
  }
  if (enableUploads) {
    if (!upload1MiB || upload1MiB.byteLength !== 1024 * 1024) {
      errors.push("UPLOAD_1M_PATH must point to an exact 1 MiB valid PNG");
    }
    if (!upload5MiB || upload5MiB.byteLength !== 5 * 1024 * 1024) {
      errors.push("UPLOAD_5M_PATH must point to an exact 5 MiB valid PNG");
    }
    if (mode === "smoke" && !accounts[0].can_upload_community_logo) {
      errors.push("smoke account must have can_upload_community_logo=true and matching permission");
    }
  }
  return errors;
}

function requiredAccountCount() {
  if (mode === "arrival") return arrivalMaxVus;
  if (mode === "capacity" || mode === "soak") return targetVus;
  if (mode === "upload") return uploadMaxVus;
  return 1;
}

function requiredLoginCodes() {
  if (mode === "smoke") return 1;
  if (mode === "login") {
    return (
      loginRatePerMinute * loginDurationMinutes
    );
  }
  return 1;
}

function stateForVu() {
  if (vuState) return vuState;
  const index = Number(exec.vu.idInTest) - 1;
  if (index < 0 || index >= accounts.length) fail(`no isolated account for VU index ${index}`);
  vuState = JSON.parse(JSON.stringify(accounts[index]));
  vuState.nextRefreshAt =
    Date.now() + randomBetween(refreshMinMinutes, refreshMaxMinutes) * 60 * 1000;
  vuState.writeSequence = 0;
  vuState.uploadSequence = 0;
  return vuState;
}

function runBusinessOperation(state) {
  const started = Date.now();
  maybeRefresh(state);
  if (state.role === "resident") {
    residentOperation(state);
    operationDuration.add(Date.now() - started, { operation: "resident_home" });
    return;
  }
  const roll = Math.random() * 100;
  if (roll < 30) staffHome(state);
  else if (roll < 55) buildingQuery(state, false);
  else if (roll < 75) details(state, false);
  else if (roll < 90) statistics(state);
  else if (roll < 98 && enableMutations) updateBuilding(state, false);
  else if (enableUploads) uploadFixture(state);
  else staffHome(state);
  operationDuration.add(Date.now() - started, { operation: operationForRoll(roll) });
}

function operationForRoll(roll) {
  if (roll < 30) return "staff_home";
  if (roll < 55) return "building_query";
  if (roll < 75) return "detail";
  if (roll < 90) return "statistics";
  if (roll < 98) return "building_write";
  return "upload";
}

function staffHome(state) {
  const first = sendBatch(state, "staff_home", [
    getSpec("/profile", "GET /profile", "profile", "core_read", (body) =>
      sameId(body?.data?.user_id, state.user_id),
    ),
    getSpec("/auth/session/scopes", "GET /auth/session/scopes", "scope_list", "core_read", (body) =>
      Array.isArray(body?.data),
    ),
    getSpec("/communities", "GET /communities", "communities", "core_read", (body) =>
      Array.isArray(body?.data?.items),
    ),
    getSpec("/buildings?page_size=20", "GET /buildings", "building_list", "core_read", (body) =>
      Array.isArray(body?.data?.items),
    ),
  ]);
  if (!first.every((result) => result.ok)) return;

  const detail = sendJson(
    state,
    "GET",
    `/buildings/${state.building_id}`,
    undefined,
    tags("building_detail", "core_read", "GET /buildings/{building_id}", "staff_home"),
    (body) => sameId(body?.data?.building_id, state.building_id),
  );
  const unitIds = Array.isArray(detail.body?.data?.units)
    ? detail.body.data.units.map((unit) => unit.unit_id)
    : state.unit_ids;
  if (unitIds.length) {
    sendBatch(
      state,
      "staff_home_rooms",
      unitIds.map((unitId) =>
        getSpec(
          `/units/${unitId}/rooms`,
          "GET /units/{unit_id}/rooms",
          "unit_rooms",
          "core_read",
          (body) => sameId(body?.data?.unit_id, unitId) && Array.isArray(body?.data?.items),
        ),
      ),
    );
  }
}

function residentOperation(state) {
  sendBatch(state, "resident_home", [
    getSpec("/profile", "GET /profile", "profile", "core_read", (body) =>
      sameId(body?.data?.user_id, state.user_id),
    ),
    getSpec(
      "/resident/dashboard",
      "GET /resident/dashboard",
      "resident_dashboard",
      "core_read",
      (body) => body?.data !== undefined,
    ),
  ]);
}

function buildingQuery(state, forceCursor) {
  const variant = forceCursor ? 3 : Math.floor(Math.random() * 4);
  let query = "page_size=20";
  if (variant === 0) query += `&query=${encodeURIComponent(state.building_name.slice(0, 20))}`;
  if (variant === 1) query += "&status=active";
  if (variant === 2) query += "&overdue_only=true";
  const first = sendJson(
    state,
    "GET",
    `/buildings?${query}`,
    undefined,
    tags("building_query", "core_read", "GET /buildings", "building_query"),
    (body) => Array.isArray(body?.data?.items) && typeof body?.data?.has_more === "boolean",
  );
  const cursor = first.body?.data?.next_cursor;
  if ((forceCursor || variant === 3) && cursor) {
    sendJson(
      state,
      "GET",
      `/buildings?page_size=20&cursor=${encodeURIComponent(cursor)}`,
      undefined,
      tags("building_cursor", "core_read", "GET /buildings", "building_query"),
      (body) => Array.isArray(body?.data?.items),
    );
  }
}

function details(state, both) {
  const buildingSelected = Math.random() < 0.5;
  if (both || buildingSelected) {
    sendJson(
      state,
      "GET",
      `/buildings/${state.building_id}`,
      undefined,
      tags("building_detail", "core_read", "GET /buildings/{building_id}", "detail"),
      (body) => sameId(body?.data?.building_id, state.building_id),
    );
  }
  if (both || !buildingSelected) {
    sendJson(
      state,
      "GET",
      `/rooms/${state.room_id}`,
      undefined,
      tags("room_detail", "core_read", "GET /rooms/{room_id}", "detail"),
      (body) => sameId(body?.data?.room_id, state.room_id),
    );
  }
}

function statistics(state) {
  sendBatch(state, "statistics", [
    getSpec(
      `/statistics/dashboard?year=${businessYear}`,
      "GET /statistics/dashboard",
      "statistics_dashboard",
      "core_read",
      (body) => body?.data?.year === businessYear && Array.isArray(body?.data?.cards),
    ),
    getSpec(
      `/statistics/summary?year=${businessYear}`,
      "GET /statistics/summary",
      "statistics_summary",
      "core_read",
      (body) => body?.data?.year === businessYear && Array.isArray(body?.data?.cards),
    ),
    getSpec(
      `/statistics/overview?year=${businessYear}`,
      "GET /statistics/overview",
      "statistics_overview",
      "core_read",
      (body) => body?.data?.year === businessYear,
    ),
  ]);
}

function updateBuilding(state, forceReplay) {
  state.writeSequence += 1;
  const newName = `perf-vu-${exec.vu.idInTest}-${state.writeSequence}`.slice(0, 50);
  const idempotencyKey = uuidV4();
  const requestBody = { name: newName, version: Number(state.building_version) };
  const requestTags = tags(
    "building_patch",
    "core_write",
    "PATCH /buildings/{building_id}",
    "building_write",
  );
  const first = sendJson(
    state,
    "PATCH",
    `/buildings/${state.building_id}`,
    requestBody,
    requestTags,
    (body) =>
      sameId(body?.data?.building_id, state.building_id) &&
      body?.data?.name === newName &&
      Number(body?.data?.version) > Number(requestBody.version),
    { "Idempotency-Key": idempotencyKey },
  );
  if (!first.ok) return;
  state.building_name = newName;
  state.building_version = Number(first.body.data.version);

  const readback = sendJson(
    state,
    "GET",
    `/buildings/${state.building_id}`,
    undefined,
    tags(
      "building_write_readback",
      "core_read",
      "GET /buildings/{building_id}",
      "building_write_verification",
    ),
    (body) =>
      sameId(body?.data?.building_id, state.building_id) &&
      body?.data?.name === newName &&
      Number(body?.data?.version) === state.building_version,
  );
  if (!readback.ok) return;

  if (forceReplay || Math.random() < 0.1) {
    sendJson(
      state,
      "PATCH",
      `/buildings/${state.building_id}`,
      requestBody,
      tags(
        "building_patch_replay",
        "core_write",
        "PATCH /buildings/{building_id}",
        "building_write_idempotency",
      ),
      (body) =>
        body?.data?.idempotency_replayed === true &&
        Number(body?.data?.version) === state.building_version,
      { "Idempotency-Key": idempotencyKey },
    );
  }
}

function uploadFixture(state, forcedTarget, forcedSize, forceReplay) {
  state.uploadSequence += 1;
  const target =
    forcedTarget ||
    (state.can_upload_community_logo && state.uploadSequence % 5 === 0
      ? "community_logo"
      : "avatar");
  const size = forcedSize || (state.uploadSequence % 2 === 0 ? "5mib" : "1mib");
  if (target === "community_logo" && !state.can_upload_community_logo) {
    fail("selected account is not authorized for community-logo upload");
  }
  const bytes = size === "5mib" ? upload5MiB : upload1MiB;
  const path =
    target === "community_logo"
      ? `/communities/${state.community_id}/logo`
      : "/profile/avatar";
  const name =
    target === "community_logo"
      ? "POST /communities/{community_id}/logo"
      : "POST /profile/avatar";
  const idempotencyKey = uuidV4();
  const expectedBytes = size === "5mib" ? 5 * 1024 * 1024 : 1024 * 1024;
  const payload = { file: http.file(bytes, `${target}-${size}.png`, "image/png") };
  const first = sendMultipart(
    state,
    path,
    payload,
    tags(`${target}_${size}`, "upload", name, target, { size }),
    (body) => Number(body?.data?.size_bytes) === expectedBytes,
    idempotencyKey,
  );
  if ((forceReplay || Math.random() < 0.05) && first.ok) {
    sendMultipart(
      state,
      path,
      payload,
      tags(`${target}_${size}_replay`, "upload", name, `${target}_idempotency`, { size }),
      (body) =>
        body?.data?.idempotency_replayed === true &&
        Number(body?.data?.size_bytes) === expectedBytes,
      idempotencyKey,
    );
  }
}

function bindScope(state) {
  const scopes = sendJson(
    state,
    "GET",
    "/auth/session/scopes",
    undefined,
    tags("scope_list", "core_read", "GET /auth/session/scopes", "smoke_scope"),
    (body) => Array.isArray(body?.data),
  );
  if (!scopes.ok) return;
  const matching = scopes.body.data.some(
    (scope) => sameId(scope.tenant_id, state.tenant_id) && sameId(scope.community_id, state.community_id),
  );
  if (!matching) fail("smoke account does not expose the expected tenant/community scope");
  sendJson(
    state,
    "POST",
    "/auth/session/scope",
    { tenant_id: state.tenant_id, community_id: state.community_id },
    tags("scope_bind", "core_write", "POST /auth/session/scope", "smoke_scope"),
    (body) =>
      sameId(body?.data?.tenant_id, state.tenant_id) &&
      sameId(body?.data?.community_id, state.community_id),
  );
}

function maybeRefresh(state) {
  if (Date.now() >= state.nextRefreshAt) refreshSession(state, false);
}

function refreshSession(state, forced) {
  const result = sendJson(
    state,
    "POST",
    "/auth/refresh",
    { refresh_token: state.refresh_token },
    tags("auth_refresh", "auth", "POST /auth/refresh", forced ? "smoke_refresh" : "refresh"),
    (body) =>
      typeof body?.data?.access_token === "string" &&
      typeof body?.data?.refresh_token === "string",
    {},
    false,
  );
  if (result.ok) {
    state.access_token = result.body.data.access_token;
    state.refresh_token = result.body.data.refresh_token;
    state.nextRefreshAt =
      Date.now() + randomBetween(refreshMinMinutes, refreshMaxMinutes) * 60 * 1000;
  }
}

function loginWithCode(code, expectedUserId) {
  return sendJson(
    null,
    "POST",
    "/auth/wechat/login",
    {
      code,
      privacy_consent: {
        privacy_policy_version: __ENV.PRIVACY_POLICY_VERSION,
        service_terms_version: __ENV.SERVICE_TERMS_VERSION,
        agreed: true,
        consented_at: new Date().toISOString(),
      },
    },
    tags("wechat_login", "login", "POST /auth/wechat/login", "login"),
    (body) =>
      typeof body?.data?.access_token === "string" &&
      typeof body?.data?.refresh_token === "string" &&
      (!expectedUserId || sameId(body?.data?.user?.id, expectedUserId)),
    {},
    false,
  );
}

function sendBatch(state, operation, specs) {
  const prepared = specs.map((spec) => ({ ...spec, tags: tagsForState(spec.tags, state) }));
  const requests = prepared.map((spec) => ({
    method: "GET",
    url: `${baseUrl}${spec.path}`,
    params: requestParams(state, spec.tags),
  }));
  batchWidth.add(requests.length, { operation });
  const responses = http.batch(requests);
  return responses.map((response, index) =>
    recordResponse(response, prepared[index].tags, prepared[index].validator),
  );
}

function sendJson(
  state,
  method,
  path,
  body,
  requestTags,
  validator,
  extraHeaders = {},
  authenticated = true,
) {
  const effectiveTags = tagsForState(requestTags, authenticated ? state : null);
  const params = requestParams(authenticated ? state : null, effectiveTags, {
    "Content-Type": "application/json",
    ...extraHeaders,
  });
  const response = http.request(
    method,
    `${baseUrl}${path}`,
    body === undefined ? null : JSON.stringify(body),
    params,
  );
  return recordResponse(response, effectiveTags, validator);
}

function sendMultipart(state, path, payload, requestTags, validator, idempotencyKey) {
  const effectiveTags = tagsForState(requestTags, state);
  const response = http.post(
    `${baseUrl}${path}`,
    payload,
    requestParams(state, effectiveTags, { "Idempotency-Key": idempotencyKey }),
  );
  return recordResponse(response, effectiveTags, validator);
}

function requestParams(state, requestTags, extraHeaders = {}) {
  const headers = { Accept: "application/json", ...extraHeaders };
  if (state?.access_token) headers.Authorization = `Bearer ${state.access_token}`;
  return {
    headers,
    tags: requestTags,
    timeout: `${requestTimeoutSeconds}s`,
    redirects: 0,
  };
}

function recordResponse(response, requestTags, validator) {
  const body = responseJson(response);
  const status = Number(response.status || 0);
  const timeout = status === 0 || /timeout/i.test(String(response.error || ""));
  const limited = status === 429;
  const serverError = status >= 500 && status <= 599;
  const clientError = status >= 400 && status <= 499;
  const httpOk = status >= 200 && status <= 299;
  let valid = false;
  if (httpOk) {
    try {
      valid = validator ? Boolean(validator(body, response)) : body?.data !== undefined;
    } catch (_) {
      valid = false;
    }
  }
  const effective = httpOk && valid && !limited;
  const businessFailure = (!httpOk && !limited && !serverError && !timeout) || (httpOk && !valid);
  const metricTags = {
    endpoint: requestTags.endpoint,
    class: requestTags.class,
    operation: requestTags.operation,
    role: requestTags.role,
    size: requestTags.size || "none",
  };
  const duration = Number(response.timings?.duration || 0);

  endpointDuration.add(duration, metricTags);
  if (isMeasurementWindow()) {
    measuredRequests.add(1, metricTags);
    measuredRequestDuration.add(duration, metricTags);
    if (effective) {
      measuredEffectiveRequests.add(1, metricTags);
      measuredEffectiveRequestDuration.add(duration, metricTags);
    }
  }
  if (requestTags.class === "core_read") coreReadDuration.add(duration, metricTags);
  if (requestTags.class === "core_write") coreWriteDuration.add(duration, metricTags);
  if (requestTags.class === "login") loginDuration.add(duration, metricTags);
  if (requestTags.class === "upload") uploadDuration.add(duration, metricTags);
  if (effective) {
    effectiveRequests.add(1, metricTags);
    effectiveRequestDuration.add(duration, metricTags);
  }
  if (clientError) http4xx.add(1, metricTags);
  if (serverError) http5xx.add(1, metricTags);
  if (limited) rateLimited.add(1, metricTags);
  if (timeout) timedOut.add(1, metricTags);
  if (businessFailure) businessFailures.add(1, metricTags);
  serverErrorRate.add(serverError, metricTags);
  timeoutRate.add(timeout, metricTags);
  rateLimitedRate.add(limited, metricTags);
  businessFailureRate.add(businessFailure, metricTags);
  effectiveSuccessRate.add(effective, metricTags);
  check(
    response,
    {
      "HTTP status is 2xx": () => httpOk,
      "response matches business contract": () => valid,
      "response is not rate limited": () => !limited,
    },
    metricTags,
  );
  return { ok: effective, body, status };
}

function getSpec(path, name, endpoint, requestClass, validator) {
  return { path, tags: tags(endpoint, requestClass, name, endpoint), validator };
}

function tags(endpoint, requestClass, name, operation, extra = {}) {
  return { endpoint, class: requestClass, name, operation, ...extra };
}

function tagsForState(requestTags, state) {
  return { ...requestTags, role: state?.role || "anonymous" };
}

function responseJson(response) {
  try {
    return response.json();
  } catch (_) {
    return null;
  }
}

function sameId(actual, expected) {
  return String(actual || "").toLowerCase() === String(expected || "").toLowerCase();
}

function loginCodeValue(entry) {
  return typeof entry === "string" ? entry : entry.code;
}

function randomBetween(minimum, maximum) {
  return minimum + Math.random() * (maximum - minimum);
}

function uuidV4() {
  return "xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx".replace(/[xy]/g, (character) => {
    const value = Math.floor(Math.random() * 16);
    const nibble = character === "x" ? value : (value & 0x3) | 0x8;
    return nibble.toString(16);
  });
}

function numberEnv(name, fallback, minimum, maximum) {
  const raw = __ENV[name];
  const value = raw === undefined || raw === "" ? fallback : Number(raw);
  if (!Number.isFinite(value) || value < minimum || value > maximum) {
    throw new Error(`${name} must be between ${minimum} and ${maximum}`);
  }
  return value;
}

export function handleSummary(data) {
  const totalHttpRequests = metricValue(data, "http_reqs", "count");
  const windowSeconds = measurementWindowSeconds();
  const rawCount = metricValue(data, "measured_requests", "count");
  const effectiveCount = metricValue(data, "measured_effective_requests", "count");
  const rawRps = windowSeconds ? rawCount / windowSeconds : metricValue(data, "http_reqs", "rate");
  const effectiveRps = windowSeconds
    ? effectiveCount / windowSeconds
    : metricValue(data, "effective_requests", "rate");
  const effectiveAverageMs = metricValue(data, "measured_effective_request_duration", "avg");
  const rawAverageMs = metricValue(data, "measured_request_duration", "avg");
  const counts = roleCounts();
  const noHttpExecuted = totalHttpRequests === 0;
  const derived = {
    status: noHttpExecuted ? "blocked" : "load-metrics-only",
    capacity_verdict: noHttpExecuted
      ? "blocked: no HTTP load executed"
      : "not verified until correlated host/container/Nginx/API/PostgreSQL evidence is reviewed",
    mode,
    target_label: __ENV.TARGET_LABEL || "not provided",
    test_version: __ENV.TEST_VERSION || "not provided",
    data_scale: __ENV.DATA_SCALE_LABEL || "not provided",
    configured_vus: configuredVusForMode(),
    role_counts: counts,
    role_percent: rolePercentages(counts),
    staff_operation_weights_percent: operationWeights,
    think_time_seconds: mode === "arrival" ? 0 : [thinkMinSeconds, thinkMaxSeconds],
    target_operations_per_second: mode === "arrival" ? arrivalOperationsPerSecond : null,
    measurement_window: measurementWindowLabel(),
    measurement_window_seconds: windowSeconds,
    actual_raw_rps: rawRps,
    actual_effective_rps: effectiveRps,
    mean_raw_inflight_requests_estimate: rawRps * (rawAverageMs / 1000),
    mean_effective_inflight_requests_estimate: effectiveRps * (effectiveAverageMs / 1000),
    observed_active_requests: null,
    concurrency_note:
      "Estimates use Little's Law; use Nginx/application active-request monitoring for observed concurrent requests.",
    dropped_iterations: metricValue(data, "dropped_iterations", "count"),
    http_4xx: metricValue(data, "http_4xx", "count"),
    http_5xx: metricValue(data, "http_5xx", "count"),
    rate_limited_requests: metricValue(data, "rate_limited_requests", "count"),
    timed_out_requests: metricValue(data, "timed_out_requests", "count"),
    business_failures: metricValue(data, "business_failures", "count"),
    threshold_failures: thresholdFailures(data),
  };
  const textSummary = [
    "\n=== 脱敏容量测试摘要 ===",
    `模式: ${derived.mode}`,
    `版本: ${derived.test_version}`,
    `数据规模: ${derived.data_scale}`,
    `角色计数: ${JSON.stringify(derived.role_counts)}`,
    `角色比例(%): ${JSON.stringify(derived.role_percent)}`,
    `测量窗口: ${derived.measurement_window}`,
    ...(derived.target_operations_per_second === null
      ? []
      : [`目标业务操作到达率: ${formatNumber(derived.target_operations_per_second)} ops/s`]),
    `原始 RPS: ${formatNumber(derived.actual_raw_rps)}`,
    `有效 RPS（排除 429/非 2xx/业务失败）: ${formatNumber(derived.actual_effective_rps)}`,
    `平均有效并发请求估算: ${formatNumber(derived.mean_effective_inflight_requests_estimate)}`,
    `dropped iterations: ${derived.dropped_iterations}`,
    `4xx/5xx/429/超时/业务失败: ${derived.http_4xx}/${derived.http_5xx}/${derived.rate_limited_requests}/${derived.timed_out_requests}/${derived.business_failures}`,
    `k6 阈值失败: ${derived.threshold_failures.join(", ") || "none"}`,
    `容量结论: ${derived.capacity_verdict}`,
    "==========================\n",
  ].join("\n");
  const outputs = { stdout: textSummary };
  if (__ENV.SUMMARY_JSON) {
    outputs[__ENV.SUMMARY_JSON] = JSON.stringify({ derived, k6: data }, null, 2);
  }
  return outputs;
}

function roleCounts() {
  return participatingAccounts().reduce((counts, account) => {
    const role = account.role || "unknown";
    counts[role] = (counts[role] || 0) + 1;
    return counts;
  }, {});
}

function rolePercentages(counts) {
  const total = Object.values(counts).reduce((sum, count) => sum + count, 0);
  return Object.fromEntries(
    Object.entries(counts).map(([role, count]) => [
      role,
      total ? Math.round((count * 10000) / total) / 100 : 0,
    ]),
  );
}

function participatingAccounts() {
  return accounts.slice(0, requiredAccountCount());
}

function isMissingOrPlaceholder(value) {
  const normalized = String(value ?? "").trim();
  return normalized === "" || normalized.startsWith("<");
}

function requireUnique(items, field, errors, label) {
  const values = items.map((item) => item[field]).filter((value) => !isMissingOrPlaceholder(value));
  if (new Set(values).size !== values.length) errors.push(`${label} must be unique`);
}

function isMeasurementWindow() {
  if (mode !== "capacity" && mode !== "soak") return true;
  if (exec.scenario.name !== "mixed_business") return false;
  const elapsedMs = Date.now() - Number(exec.scenario.startTime);
  return elapsedMs >= 2 * 60 * 1000 && elapsedMs < (holdMinutes + 2) * 60 * 1000;
}

function measurementWindowSeconds() {
  if (mode === "capacity" || mode === "soak") return holdMinutes * 60;
  if (mode === "arrival") return arrivalMinutes * 60;
  if (mode === "login") return loginDurationMinutes * 60;
  if (mode === "upload") return uploadDurationMinutes * 60;
  return null;
}

function measurementWindowLabel() {
  if (mode === "capacity" || mode === "soak") return `steady ${holdMinutes}m (ramp/recovery excluded)`;
  if (mode === "smoke") return "single smoke iteration";
  return `scheduled ${measurementWindowSeconds()}s scenario window`;
}

function configuredVusForMode() {
  if (mode === "capacity" || mode === "soak") return targetVus;
  if (mode === "smoke") return 1;
  return null;
}

function metricValue(data, metricName, valueName) {
  return Number(data.metrics?.[metricName]?.values?.[valueName] || 0);
}

function thresholdFailures(data) {
  const failures = [];
  for (const [metricName, metric] of Object.entries(data.metrics || {})) {
    for (const [threshold, result] of Object.entries(metric.thresholds || {})) {
      if (result.ok === false) failures.push(`${metricName}:${threshold}`);
    }
  }
  return failures;
}

function formatNumber(value) {
  return Number.isFinite(value) ? value.toFixed(3) : "0.000";
}
