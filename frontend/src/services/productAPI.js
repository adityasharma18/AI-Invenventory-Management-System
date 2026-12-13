import axios from "axios";

const API = axios.create({
  baseURL: import.meta.env.VITE_API_URL
});

// ── Send the login token with every request ────────────────────────────────
const getToken = () => {
  const direct = sessionStorage.getItem("token") || localStorage.getItem("token");
  if (direct) return direct;
  try { return JSON.parse(localStorage.getItem("user") || "{}").token || null; }
  catch { return null; }
};

API.interceptors.request.use((config) => {
  const token = getToken();
  if (token) config.headers.Authorization = `Bearer ${token}`;
  return config;
});

// ── Expired / invalid login → back to the login page ───────────────────────
API.interceptors.response.use(
  (res) => res,
  (error) => {
    const isLoginCall = error.config?.url?.includes("/auth/login");
    if (error.response?.status === 401 && !isLoginCall) {
      localStorage.removeItem("user");
      localStorage.removeItem("token");
      sessionStorage.removeItem("token");
      if (window.location.pathname !== "/login") window.location.href = "/login";
    }
    return Promise.reject(error);
  }
);

// ── Server status (public; also wakes a sleeping free-tier server) ─────────
export const pingServer           = ()         => API.get("/", { timeout: 90000 });

// ── Auth ───────────────────────────────────────────────────────────────────
export const loginUser            = (data)     => API.post("/auth/login",           data, { timeout: 70000 });
export const registerUser         = (data)     => API.post("/auth/register",        data);  // public sign-up → viewer, needs email code
export const verifyEmail          = (email, code, password) => API.post("/auth/verify-email", { email, code, password });
export const resendVerification   = (email)    => API.post("/auth/resend-verification", { email });
export const createUser           = (data)     => API.post("/auth/create-user",     data);
export const getUsers             = ()         => API.get("/auth/users");
export const updateUser           = (id, data) => API.put(`/auth/users/${id}`,      data);
export const deleteUser           = (id)       => API.delete(`/auth/users/${id}`);
export const forgotPassword       = (email)               => API.post("/auth/forgot-password", { email });
export const verifyOtp            = (email, otp)          => API.post("/auth/verify-otp", { email, otp });
export const resetPassword        = (resetToken, password) => API.post("/auth/reset-password", { reset_token: resetToken, password });

// ── Products ───────────────────────────────────────────────────────────────
export const getProducts    = (params) => API.get("/products",       { params });  // supports ?category=&search=&low_stock=
export const getProduct     = (id)     => API.get(`/products/${id}`);
export const createProduct  = (data)   => API.post("/products",       data);
export const updateProduct  = (id, data) => API.put(`/products/${id}`, data);
export const deleteProduct  = (id)     => API.delete(`/products/${id}`);
export const bulkUpload     = (file)   => {
  const form = new FormData();
  form.append("file", file);
  return API.post("/products/bulk-upload", form, {
    headers: { "Content-Type": "multipart/form-data" },
  });
};

// ── Orders ─────────────────────────────────────────────────────────────────
export const getOrders     = (params)     => API.get("/orders",        { params });  // supports ?status=&product_id=
export const getOrder      = (id)         => API.get(`/orders/${id}`);
export const createOrder   = (data)       => API.post("/orders",        data);       
export const updateOrder   = (id, data)   => API.put(`/orders/${id}`,   data);
export const deleteOrder   = (id)         => API.delete(`/orders/${id}`);

// ── Suppliers ──────────────────────────────────────────────────────────────
export const getSuppliers    = ()         => API.get("/suppliers");
export const getSupplier     = (id)       => API.get(`/suppliers/${id}`);
export const createSupplier  = (data)     => API.post("/suppliers",      data);      
export const updateSupplier  = (id, data) => API.put(`/suppliers/${id}`, data);      
export const deleteSupplier  = (id)       => API.delete(`/suppliers/${id}`);
export const getSupplierProducts = (id)   => API.get(`/suppliers/${id}/products`);

// ── Analytics ──────────────────────────────────────────────────────────────
export const getAnalytics    = ()         => API.get("/analytics");
export const getKPIs         = ()         => API.get("/analytics/kpis");
export const getInsights     = ()         => API.get("/analytics/insights");

// ── Forecast ───────────────────────────────────────────────────────────────
export const getForecast            = ()   => API.get("/forecast");
export const getProductForecast     = (id) => API.get(`/forecast/${id}`);
export const getSalesHistorySummary = ()   => API.get("/forecast/sales-history/summary");
export const clearSalesHistory      = ()   => API.delete("/forecast/sales-history");
export const uploadSalesHistory     = (file) => {
  const form = new FormData();
  form.append("file", file);
  return API.post("/forecast/sales-history", form, {
    headers: { "Content-Type": "multipart/form-data" },
  });
};

// ── Stock History ──────────────────────────────────────────────────────────
export const getHistory             = (id)     => API.get(`/history/${id}`);
export const getHistorySummary      = (id)     => API.get(`/history/${id}/summary`);
export const getAllHistory           = (params) => API.get("/history",        { params });

// ── Notifications ──────────────────────────────────────────────────────────
export const getNotifications       = (params) => API.get("/notifications",   { params });
export const getNotificationCount   = ()       => API.get("/notifications/count");

// ── AI Assistant ───────────────────────────────────────────────────────────
export const askAI         = (question) => API.get("/ai/ask",     { params: { question } });
export const getAISummary  = ()         => API.get("/ai/summary");