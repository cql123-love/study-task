/* Browser checks use the actual unconfigured app, not mocked successful model replies. */
const fs = require("node:fs");
const path = require("node:path");
const assert = require("node:assert/strict");
const pkg = name => require(path.join(process.env.CAMPUSEVENT_NODE_MODULES || "", name));
const { chromium } = pkg("playwright");
const root = path.resolve(__dirname,"..");
const output = path.join(root,"docs","agent","verification");
const base = process.env.STUDYAGENT_PREVIEW || "http://127.0.0.1:5093";
assert.match(base,/^http:\/\/(127\.0\.0\.1|localhost):\d+$/);
fs.mkdirSync(path.join(output,"images"),{recursive:true});
(async()=>{
  const browser=await chromium.launch({headless:true,channel:process.env.CAMPUSEVENT_BROWSER_CHANNEL || "msedge"});
  try {
    const context=await browser.newContext();
    const page=await context.newPage();
    const errors=[];
    page.on("pageerror",error=>errors.push(String(error)));
    const results=[];
    for(const [width,height,label] of [[1440,1000,"desktop"],[390,844,"mobile"]]){
      await page.setViewportSize({width,height});
      await page.goto(base);
      await page.waitForFunction(()=>document.querySelector("#assignment-count").textContent==="3");
      for(const view of ["chat","assignments","tasks","traces"]){
        await page.locator(`[data-view="${view}"]`).click();
        assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth+1),false,`${label}/${view} overflow`);
        const outside=await page.locator("button:visible").evaluateAll(buttons=>buttons
          .filter(b=>b.scrollWidth>b.clientWidth+2).map(b=>b.textContent));
        assert.deepEqual(outside,[],`${label}/${view} button text overflow`);
        await page.screenshot({path:path.join(output,"images",`${label}-${view}.png`),fullPage:true});
        results.push({viewport:label,view,noPageOverflow:true});
      }
      await page.locator('[data-view="tasks"]').click();
      await page.locator("#task-priority").selectOption("高");
      assert.equal(await page.locator("#task-rows tr").count(),1);
      await page.locator('[data-view="chat"]').click();
      await page.locator("#message-input").fill("下周作业有哪些？");
      await page.getByRole("button",{name:"发送",exact:true}).click();
      await page.waitForFunction(()=>!document.querySelector("#send").disabled);
      assert.match(await page.locator("#messages").innerText(),/模型尚未接通/);
      const screenshot=path.join(output,"images",`${label}-unconfigured.png`);
      await page.screenshot({path:screenshot,fullPage:true});
    }
    assert.deepEqual(errors,[]);
    fs.writeFileSync(path.join(output,"browser-check.json"),JSON.stringify({
      verified_at:new Date().toISOString(),base,results,pageErrors:errors,
      flows:["navigation","task_priority_filter","unconfigured_model_truthful_error"],
      scope:"Actual browser, no API key configured. Not a real-model success demonstration.",
    },null,2));
    console.log(JSON.stringify({checks:results.length,pageErrors:errors.length}));
  } finally {await browser.close();}
})().catch(error=>{console.error(error);process.exitCode=1;});
