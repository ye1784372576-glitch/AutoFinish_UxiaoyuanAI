const http = require("http");
const fs = require("fs");
const path = require("path");

const pages = new Map([
  ["/", ["dashboard.html", "text/html"]],
  ["/dashboard.html", ["dashboard.html", "text/html"]],
  ["/dashboard.json", ["dashboard.json", "application/json"]],
]);

http.createServer((req, res) => {
  res.setHeader("Cache-Control", "no-store");
  res.setHeader("X-Content-Type-Options", "nosniff");
  const page = pages.get(req.url.split("?")[0]);
  if (!page) {
    res.writeHead(404);
    return res.end("Not found");
  }
  if (req.method !== "GET" && req.method !== "HEAD") {
    res.writeHead(405, { Allow: "GET, HEAD" });
    return res.end();
  }
  const [name, type] = page;
  fs.readFile(path.join(__dirname, name), (error, data) => {
    if (error) {
      res.writeHead(error.code === "ENOENT" ? 404 : 500);
      return res.end("File unavailable");
    }
    res.writeHead(200, { "Content-Type": type + "; charset=utf-8" });
    res.end(data);
  });
}).listen(8811, "127.0.0.1", () => console.log("dashboard on http://127.0.0.1:8811"));
