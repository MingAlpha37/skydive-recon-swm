const task = await useTaskSpace("swm-mock-erp-ego-20261223");
const page = task.page("p1");
console.log(await page.snapshot({ scope: "full_page" }));

