// Takes the pictures of the test document. Used by frontend/flows.mjs, which `python flywheel.py document` runs
// while the app is up on the data of backend/tests/picture_data.py. Opens the app in the Edge of this PC, without a window, logged in as the
// test admin of backend/tests/conftest.py. Ready-made: do not change. See TESTING.md.
import { writeFileSync } from "node:fs";
import { chromium } from "playwright-core";

const APP = "http://localhost:5173";

// flows: { "<requirement row> <what the picture shows>": async (page) => { ...the steps on the screen... } }
// Every flow starts on the home page. Its picture is taken when its steps are done.
export async function pictures(flows) {
  const browser = await chromium.launch({ channel: "msedge" });
  const page = await browser.newPage({ viewport: { width: 1280, height: 800 } });
  page.setDefaultTimeout(10000); // a step that finds nothing gives up after 10 seconds
  await page.request.post(`${APP}/api/login`, { data: { user_name: "administrator", password: "test-password-1" } });
  const taken = {};
  for (const [name, steps] of Object.entries(flows)) {
    try {
      await page.goto(APP);
      await steps(page);
      await page.locator(".ant-spin-spinning").first().waitFor({ state: "hidden" }); // nothing is loading any more
      await page.waitForTimeout(500); // and the screen has stopped moving
      await page.screenshot({ path: `../test_report/pictures/${name}.png` });
      taken[name] = true;
    } catch (failed) {
      taken[name] = false; // the test document shows it as missing, at its requirement
      console.log(`No picture of "${name}": ${failed.message.split("\n")[0]}`);
    }
  }
  await browser.close();
  writeFileSync("../test_report/pictures/taken.json", JSON.stringify(taken));
}
