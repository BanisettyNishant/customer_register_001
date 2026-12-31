// The steps on the screen for the pictures of the test document, one flow for each task and each flow through several tasks.
import { pictures } from "./pictures.mjs";

const SAMPLES = "../samples";
const say = (page, words) => page.getByText(words, { exact: true }).first().waitFor();
const press = (page, words) => page.locator("button").filter({ hasText: words }).first().click();
const accounts = async (page) => { await press(page, "Customer accounts"); await page.getByText("Load a file").first().waitFor(); };
const month = async (page, name) => { await accounts(page); await page.locator("td").getByText(name, { exact: true }).first().click(); await say(page, "File names"); };
const version = async (page, name, number) => {
  await month(page, name);
  await page.locator("td").getByText(`Version ${number}`, { exact: true }).click();
  await say(page, "Warnings");
  await page.getByPlaceholder("Search account number").waitFor();
};
const send = async (page, file, late) => {
  await press(page, "Load a file");
  await page.setInputFiles("input[type=file]", `${SAMPLES}/${file}`);
  if (late) await page.locator(".ant-modal input[type=radio]").nth(1).check();
  await page.locator(".ant-modal button[type=submit]").click();
};
const pick = async (page, place, name) => {
  await page.locator(".ant-select").nth(place).click();
  await page.locator(".ant-select-item-option").filter({ hasText: name }).last().click();
};
const compare = async (page) => {
  await accounts(page);
  await press(page, "Compare");
  await pick(page, 0, "November 2026, version 2");
  await pick(page, 1, "December 2026, version 1");
  await say(page, "Same in both");
};
// Fails, and so shows the picture as missing, when the box is not outlined as it should be.
const outline = async (page, wanted) => {
  const found = await page.getByText("Warnings", { exact: true }).first().evaluate((box) => {
    for (let one = box; one; one = one.parentElement) if (getComputedStyle(one).borderTopColor === "rgb(249, 115, 22)" && getComputedStyle(one).borderTopWidth === "2px") return true;
    return false;
  });
  if (found !== wanted) throw new Error("the outline of the Warnings box is not as it should be");
};

await pictures({
  "6 The home page with the months": async (page) => { await page.locator("td").getByText("December 2026", { exact: true }).waitFor(); },
  "7 The versions of a month, one of them deleted": async (page) => { await month(page, "November 2026"); await page.getByText("Branch BR005 was not complete").waitFor(); },
  "14 Deleting a version asks for the reason": async (page) => {
    await month(page, "November 2026");
    await press(page, "Delete");
    await page.locator(".ant-modal textarea").fill("Balances of another month");
  },
  "11 A version with warnings has the orange outline": async (page) => { await version(page, "November 2026", 2); await outline(page, true); },
  "11 A version without warnings has no outline": async (page) => { await version(page, "October 2026", 1); await outline(page, false); },
  "8 The rows of a version, filtered on branch and status": async (page) => {
    await version(page, "December 2026", 1);
    await pick(page, 0, "BR004");
    await pick(page, 2, "Active");
    await page.waitForTimeout(1000);
    await page.locator("td").getByText("BR004", { exact: true }).first().waitFor();
  },
  "4 The dormant accounts behind the warnings": async (page) => {
    await version(page, "November 2026", 2);
    await page.getByText("Dormant with a balance above 10,00,000 (2)", { exact: true }).click();
    await page.getByText("2 rows", { exact: true }).waitFor();
  },
  "21 Each kind of warning has its rows": async (page) => {
    await version(page, "September 2026", 1);
    await page.getByText("Customer name is empty (2)", { exact: true }).click();
    await page.getByText("2 rows", { exact: true }).waitFor();
  },
  "16 The full mobile of one account": async (page) => {
    await version(page, "November 2026", 2);
    await page.locator("td button").filter({ hasText: "Show" }).first().click();
    await page.locator("td").getByText(/^\d{10}$/).nth(1).waitFor();
    await page.locator("td button").filter({ hasText: "Show" }).first().scrollIntoViewIfNeeded();
  },
  "17 The look at a full mobile on the Audit list": async (page) => {
    await press(page, "Audit");
    await page.getByText("1002000000").first().waitFor();
  },
  "18 Two months compared": async (page) => { await compare(page); await page.mouse.wheel(0, 400); await say(page, "What changed"); },
  "19 A version downloaded to Excel": async (page) => {
    await version(page, "December 2026", 1);
    const file = page.waitForEvent("download");
    await press(page, "Download to Excel");
    await file;
    await press(page, "Customer accounts");
    await page.getByText("Download December 2026, version 1").first().waitFor();
  },
  "2 The reasons a file was refused": async (page) => {
    await month(page, "November 2026");
    await send(page, "accounts-with-mistakes.csv");
    await page.getByText("See why", { exact: true }).first().click();
    await page.getByText("The file was refused.", { exact: false }).first().waitFor();
  },
  "1 A file loaded as a new version": async (page) => {
    await month(page, "December 2026");
    await send(page, "accounts-december-2026.xlsx");
    await page.locator("td").getByText("Version 2", { exact: true }).waitFor();
  },
  "12 A late branch's rows added to the latest version": async (page) => {
    await month(page, "November 2026");
    await send(page, "accounts-november-2026-late-branch.csv", true);
    await page.getByText(/6 rows added to version 2/).first().waitFor();
    await page.locator("td").getByText("126", { exact: true }).first().waitFor();
  },
  "15 A deleted version restored under its number": async (page) => {
    await month(page, "November 2026");
    await page.locator("td button").filter({ hasText: "Restore" }).click();
    await page.locator(".ant-modal-confirm button").filter({ hasText: "Yes" }).click();
    await page.getByText("Restore", { exact: true }).waitFor({ state: "detached" });
  },
});
