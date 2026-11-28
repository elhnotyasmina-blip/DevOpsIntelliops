window.onload = function () {
  window.ui = SwaggerUIBundle({
    url: "./openapi.yaml",
    dom_id: "#swagger-ui",
    deepLinking: true,
    presets: [
      SwaggerUIBundle.presets.apis,
      SwaggerUIStandalonePreset
    ],
    plugins: [
      SwaggerUIBundle.plugins.DownloadUrl
    ],
    layout: "StandaloneLayout",
    queryConfigEnabled: false,
    validatorUrl: "none",
    persistAuthorization: false,
    withCredentials: true,

    requestInterceptor: (request) => {
      const url = new URL(request.url, window.location.href);

      if (url.origin !== window.location.origin) {
        return request;
      }

      if (url.pathname.startsWith("/api/") ||
          url.pathname === "/sanctum/csrf-cookie") {

        request.headers = request.headers || {};
        request.headers["Accept"] = "application/json";

        const method = (request.method || "GET").toUpperCase();

        if (!["GET", "HEAD", "OPTIONS"].includes(method)) {
          const cookie = document.cookie
            .split("; ")
            .find(row => row.startsWith("XSRF-TOKEN="));

          if (cookie) {
            request.headers["X-XSRF-TOKEN"] =
              decodeURIComponent(cookie.substring("XSRF-TOKEN=".length));
          }
        }
      }

      return request;
    }
  });
};
