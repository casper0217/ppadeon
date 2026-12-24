// Run via firebase emulators:exec --only hosting --project demo-ppadeon.
const assert = require("node:assert/strict");
async function check() {
  for (const path of [
    "/",
    "/business",
    "/profile",
    "/login",
    "/brand",
    "/studio",
  ]) {
    const response = await fetch("http://127.0.0.1:5000" + path);
    assert.equal(response.status, 200);
    assert.match(await response.text(), /id="root"/);
    assert.match(
      response.headers.get("content-security-policy"),
      /frame-ancestors 'none'/,
    );
  }
  console.log("PASS Firebase SPA routes + CSP");
}
check().catch((err) => {
  console.error(err);
  process.exitCode = 1;
});
