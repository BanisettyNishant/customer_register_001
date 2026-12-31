import React, { useEffect, useState } from "react";
import { Space } from "antd";
import axios from "axios";
import dayjs from "dayjs";
import { SwapOutlined } from "@ant-design/icons";
import { Back, downloadState, monthName } from "./Accounts.jsx";
import { Button, DownloadBehind, Note, PageTitle, Panel, Select, Stat, Table, Tabs, TextField, Tiles, day, error, money, number, problem } from "./parts.jsx";

const PAGE = 50;
export const SHOW = { decimal: money, date: day };

// The masked mobile of one row. Show asks for the whole number, which is written down.
function Mobile({ at, account, masked }) {
  const [whole, setWhole] = useState(null);
  const show = () => axios.post(`${at}/mobile`, { account }).then((answer) => setWhole(answer.data.mobile), (failed) => error(problem(failed)));
  return whole || <>{masked} <Button type="link" size="small" onClick={show}>Show</Button></>;
}

// The rows of one version, page by page, with a search and filters. The columns are the ones the backend gives this user.
export default function AccountRows({ me, month, version, onOpen }) {
  const at = `/api/accounts/months/${month}/versions/${version}`;
  const [about, setAbout] = useState(null);
  const [asked, setAsked] = useState({ page: 1 });
  const [data, setData] = useState({});
  useEffect(() => {
    axios.get(at).then((answer) => setAbout(answer.data), (failed) => error(problem(failed)));
  }, [at]);
  useEffect(() => {
    let old = false; // a slow answer to an earlier question is dropped
    const params = Object.fromEntries(Object.entries({ ...asked, page_size: PAGE }).filter(([, value]) => value));
    const timer = setTimeout(() => axios.get(`${at}/rows`, { params }).then((answer) => { if (!old) setData(answer.data); },
                                                                           (failed) => { if (!old) { setData({ rows: [], columns: [] }); error(problem(failed)); } }), 250);
    return () => { old = true; clearTimeout(timer); };
  }, [at, asked]);
  const ask = (name) => (value) => setAsked({ ...asked, [name]: value, page: 1 });
  const full = (name) => about?.in_full.includes(name); // no search or filter on a column this user does not see in full
  const choices = (name) => (about?.choices[name] || []).map((value) => ({ value, label: value }));
  const columns = (data.columns || []).map(({ name, kind }) => (
    { title: name, dataIndex: name, align: kind === "decimal" ? "right" : undefined, render: (value, row) => (
        name === "Mobile" && value && full("Account number") && me.actions.includes("show_mobile") ? <Mobile key={row["Account number"]} at={at} account={row["Account number"]} masked={value} />
          : (SHOW[kind] || ((text) => text ?? "–"))(value)) }));
  return (
    <>
      <PageTitle title={<><Back onClick={() => onOpen(`accounts/${month}`)} /> {monthName(month)}, version {version}</>}
                 note={about && `Loaded ${dayjs(about.when).format("DD MMM YYYY HH:mm")} by ${about.by} from ${about.file_names.join(", ")}`}>
        {about && !about.deleted && <>
          <Button icon={<SwapOutlined />} onClick={() => onOpen(`accounts/compare/-/-/${month}/${version}`)}>Compare</Button>
          <DownloadBehind text="Download to Excel" make={() => axios.post(`${at}/download`)} state={downloadState} />
        </>}
      </PageTitle>
      {about?.deleted && <Note type="warning" text={`This version is deleted: ${about.reason} (by ${about.deleted_by}). Restore it to compare or download it.`} />}
      {about && (
        <Tiles>
          <Stat title="Rows" value={number(about.rows)} />
          <Stat title="Files" value={number(about.files)} />
          <Stat title="Warnings" value={number(about.warnings)} attention={about.warnings > 0} />
        </Tiles>
      )}
      <Tabs activeKey={asked.warned || "all"} onChange={(key) => ask("warned")(key === "all" ? "" : key)}
            items={[{ key: "all", label: "All rows" }, ...(about?.warned || []).map((one) => ({ key: one.name, label: `${one.name} (${number(one.rows)})` }))]} />
      <Panel flush>
        <Space wrap style={{ padding: "16px 20px" }}>
          {full("Account number") && <TextField placeholder="Search account number" style={{ width: 220 }} onChange={(event) => ask("search")(event.target.value)} />}
          {full("Branch code") && <Select placeholder="Any branch" options={choices("branch")} onChange={ask("branch")} />}
          {full("Account type") && <Select placeholder="Any account type" options={choices("account_type")} onChange={ask("account_type")} />}
          {full("Status") && <Select placeholder="Any status" options={choices("status")} onChange={ask("status")} />}
        </Space>
        <Table rowKey={(row) => (full("Account number") ? row["Account number"] : JSON.stringify(row))} rows={data.rows} columns={columns} empty="No account fits." scroll={{ x: "max-content" }}
               pagination={{ current: asked.page, pageSize: PAGE, total: data.total, showSizeChanger: false, style: { marginRight: 20 },
                             showTotal: (total) => `${number(total)} rows`, onChange: (page) => setAsked({ ...asked, page }) }} />
      </Panel>
    </>
  );
}
