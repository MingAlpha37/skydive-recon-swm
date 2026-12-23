// Replace the screenshot path below with an absolute path on your machine.
const task = await useTaskSpace("swm-mock-erp-ego-20261223");
const page = task.page("p1");
await page.selectOption("select[name=decision]", { value: "hold" });
await page.fill("input[name=reason_codes]", "MISSING_PO");
await page.click("loc=role:button[name='Submit bill decision']");
await page.waitForSelector("#review");
console.log(await page.snapshot({ scope: "full_page" }));
const shot = await page.screenshot({ path: "C:/absolute/path/to/repo/evidence/ego_mock_erp_passed.png" });
console.log("SCREENSHOT=" + shot);

