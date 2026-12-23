const NAME = "swm-mock-erp-ego-20261223";
const task = await createTaskSpace(NAME);
const page = task.page("p1");
await page.goto("http://127.0.0.1:8765/");
console.log(await page.snapshot());

