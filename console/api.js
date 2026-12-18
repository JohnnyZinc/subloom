export class ApiError extends Error {
  constructor(status, message) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

async function request(path, options = {}) {
  const init = {
    method: options.method || "GET",
    credentials: "same-origin",
    headers: { Accept: "application/json" },
    cache: "no-store",
  };
  if (options.body !== undefined) {
    init.headers["Content-Type"] = "application/json";
    init.body = JSON.stringify(options.body);
  }

  let response;
  try {
    response = await fetch(path, init);
  } catch {
    throw new ApiError(0, "无法连接到 Subloom 服务，请确认服务仍在运行");
  }

  let payload = null;
  try {
    payload = await response.json();
  } catch {
    payload = null;
  }
  if (!response.ok || payload?.ok === false) {
    throw new ApiError(
      response.status,
      payload?.error || `请求失败（HTTP ${response.status}）`,
    );
  }
  return payload;
}

export const api = {
  me: () => request("/api/auth/me"),
  login: (username, password) =>
    request("/api/auth/login", {
      method: "POST",
      body: { username, password },
    }),
  logout: () => request("/api/auth/logout", { method: "POST" }),
  updateAccount: (payload) =>
    request("/api/auth/account", { method: "PUT", body: payload }),
  meta: () => request("/api/meta"),
  getSettings: () => request("/api/settings"),
  updateProxy: (payload) =>
    request("/api/settings/proxy", { method: "PUT", body: payload }),
  updateSubscriptionSync: (payload) =>
    request("/api/settings/subscription-sync", { method: "PUT", body: payload }),
  listSubscriptions: () => request("/api/subscriptions"),
  createSubscription: (payload) =>
    request("/api/subscriptions", { method: "POST", body: payload }),
  updateSubscription: (id, payload) =>
    request(`/api/subscriptions/${id}`, { method: "PUT", body: payload }),
  deleteSubscription: (id) =>
    request(`/api/subscriptions/${id}`, { method: "DELETE" }),
  syncSubscription: (id) =>
    request(`/api/subscriptions/${id}/sync`, { method: "POST" }),
  dedupeSubscription: (id) =>
    request(`/api/subscriptions/${id}/dedupe`, { method: "POST" }),
  syncAllSubscriptions: () =>
    request("/api/subscriptions/sync-all", { method: "POST" }),
  listNodes: () => request("/api/nodes"),
  listPolicies: () => request("/api/policies"),
  getPolicy: (id) => request(`/api/policies/${id}`),
  createPolicy: (payload) =>
    request("/api/policies", { method: "POST", body: payload }),
  updatePolicy: (id, payload) =>
    request(`/api/policies/${id}`, { method: "PUT", body: payload }),
  deletePolicy: (id) => request(`/api/policies/${id}`, { method: "DELETE" }),
  testPolicyDomain: (payload) =>
    request("/api/policies/domain-test", { method: "POST", body: payload }),
  listPolicyTemplates: () => request("/api/policy-templates"),
  listRuleSets: () => request("/api/rule-sets"),
  createRuleSet: (payload) =>
    request("/api/rule-sets", { method: "POST", body: payload }),
  deleteRuleSet: (id) =>
    request(`/api/rule-sets/${id}`, { method: "DELETE" }),
  listBaseConfigs: () => request("/api/base-configs"),
  getDefaultBaseConfig: () => request("/api/base-configs/default"),
  getBaseConfig: (id) => request(`/api/base-configs/${id}`),
  createBaseConfig: (payload) =>
    request("/api/base-configs", { method: "POST", body: payload }),
  updateBaseConfig: (id, payload) =>
    request(`/api/base-configs/${id}`, { method: "PUT", body: payload }),
  deleteBaseConfig: (id) =>
    request(`/api/base-configs/${id}`, { method: "DELETE" }),
  listDeliveries: () => request("/api/deliveries"),
  getDelivery: (id) => request(`/api/deliveries/${id}`),
  previewDelivery: (id) => request(`/api/deliveries/${id}/preview`),
  createDelivery: (payload) =>
    request("/api/deliveries", { method: "POST", body: payload }),
  updateDelivery: (id, payload) =>
    request(`/api/deliveries/${id}`, { method: "PUT", body: payload }),
  deleteDelivery: (id) =>
    request(`/api/deliveries/${id}`, { method: "DELETE" }),
};
