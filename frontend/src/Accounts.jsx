import React, { useCallback, useEffect, useRef, useState } from "react";
import { Form, Space } from "antd";
import { ArrowLeftOutlined, UploadOutlined } from "@ant-design/icons";
import axios from "axios";
import dayjs from "dayjs";
import AccountRows from "./AccountRows.jsx";
import { Button, Download, FilePick, MonthPick, Note, PageTitle, Panel, Popup, Progress, Quiet, Table, Tag, error, number, problem, success } from "./parts.jsx";

export const monthName = (month) => dayjs(`${month}-01`).format("MMMM YYYY");
export const Back = ({ onClick }) => <Button type="text" icon={<ArrowLeftOutlined />} onClick={onClick} aria-label="Back" />;
export const Warnings = ({ count }) => (count ? <Tag color="gold">{number(count)}</Tag> : <Quiet>0</Quiet>);
const clickable = (open) => (row) => ({ onClick: () => open(row), style: { cursor: "pointer" } });

// The months, each with its latest version. Also on the home page. `again`: a number that changes when the list must be read again.
export function Months({ onOpen, again }) {
  const [rows, setRows] = useState();
  useEffect(() => {
    axios.get("/api/accounts/months").then((answer) => setRows(answer.data.months), (failed) => { setRows([]); error(problem(failed)); });
  }, [again]);
  const latest = (show) => (_, one) => (one.latest ? show(one.latest) : <Quiet>–</Quiet>);
  const columns = [
    { title: "Month", render: (_, one) => <span style={{ fontWeight: 500 }}>{monthName(one.month)}</span> },
    { title: "Latest version", render: (_, one) => (one.latest ? `Version ${one.latest.version}` : <Quiet>All versions are deleted</Quiet>) },
    { title: "Rows", align: "right", render: latest((version) => number(version.rows)) },
    { title: "Warnings", align: "right", render: latest((version) => <Warnings count={version.warnings} />) },
    { title: "Loaded", render: latest((version) => <>{dayjs(version.when).format("DD MMM YYYY HH:mm")} <Quiet>by {version.by}</Quiet></>) },
  ];
  return (
    <Panel title="Months" flush>
      <Table rowKey="month" rows={rows} columns={columns} empty="No month yet. Load the first file to start." onRow={clickable((one) => onOpen(`accounts/${one.month}`))} />
    </Panel>
  );
}

// Picks the month and the file. The load itself goes on behind.
function LoadFile({ month, onClose, onSent }) {
  const [file, setFile] = useState(null);
  const [picked, setPicked] = useState(month || "");
  const [busy, setBusy] = useState(false);
  const send = () => {
    const body = new FormData();
    body.append("month", picked);
    body.append("file", file);
    setBusy(true);
    axios.post("/api/accounts/load", body).then(() => { success("The file is being loaded. You can go on working."); onSent(); onClose(); },
                                                (failed) => error(problem(failed))).finally(() => setBusy(false));
  };
  return (
    <Popup title="Load a file" open onClose={onClose}>
      <Form layout="vertical" onFinish={send}>
        <Form.Item label="Month"><MonthPick value={picked} onChange={setPicked} style={{ width: "100%" }} /></Form.Item>
        <Form.Item label="File" extra="CSV or Excel (.xlsx), with the eight columns of an account."><FilePick accept=".csv,.xlsx" onPick={setFile} /></Form.Item>
        <Quiet style={{ display: "block", marginBottom: 16 }}>The file becomes a new version of the month. Earlier versions are kept.</Quiet>
        <Button type="primary" htmlType="submit" block loading={busy} disabled={!file || !picked}>Load</Button>
      </Form>
    </Popup>
  );
}

const STATES = { queued: ["default", "Waiting"], running: ["gold", "Running"], completed: ["green", "Loaded"], failed: ["red", "Failed"],
                 cancelled: ["default", "Cancelled"], timed_out: ["red", "Stopped"] };

// Why a file was refused: each reason with its number of rows, and the rows to download.
function Refused({ one, onClose }) {
  const columns = [
    { title: "Reason", dataIndex: "reason" },
    { title: "Rows", dataIndex: "rows", align: "right", render: (rows) => (rows === null ? <Quiet>whole file</Quiet> : number(rows)) },
  ];
  return (
    <Popup title={one.title} open width={640} onClose={onClose}>
      <Note type="error" text="The file was refused. Nothing of it was kept." />
      <Table rowKey="reason" rows={one.reasons} columns={columns} size="small" />
      {one.bad_rows > 0 && (
        <Space style={{ marginTop: 16 }}>
          <Download type="primary" text="Download the failing rows" make={() => axios.post(`/api/accounts/work/${one.id}/failing-rows`)} />
          <Quiet>{number(one.bad_rows)} rows, with the reason beside each</Quiet>
        </Space>
      )}
    </Popup>
  );
}

// The user's loads of today with their state. Read again every two seconds while one of them is not finished.
function TodaysWork({ again, onFinished, onOpen }) {
  const [work, setWork] = useState([]);
  const [refused, setRefused] = useState(null);
  const open = useRef(0); // how many were not finished at the last look
  useEffect(() => {
    let timer;
    let gone = false;
    const look = () => axios.get("/api/accounts/work").then((answer) => {
      if (gone) return;
      const going = answer.data.work.filter((one) => ["queued", "running"].includes(one.status)).length;
      if (going < open.current) onFinished();
      open.current = going;
      setWork(answer.data.work);
      if (going) timer = setTimeout(look, 2000);
    }, () => { if (!gone && open.current) timer = setTimeout(look, 5000); });
    look();
    return () => { gone = true; clearTimeout(timer); };
  }, [again, onFinished]);
  if (!work.length) return null;
  const columns = [
    { title: "File", render: (_, one) => <><div style={{ fontWeight: 500 }}>{one.title}</div><Quiet>{dayjs(one.when).format("HH:mm")}</Quiet></> },
    { title: "State", width: 130, render: (_, one) => <Tag color={STATES[one.status][0]}>{one.reasons ? "Refused" : STATES[one.status][1]}</Tag> },
    { title: "How far", render: (_, one) => (one.status === "running" ? <Progress done={one.done} total={one.total} text={one.step} />
        : one.reasons ? `${number(one.reasons.length)} ${one.reasons.length === 1 ? "reason" : "reasons"}`
        : one.result ? <>{number(one.result.rows)} rows as version {one.result.version}
            {one.result.left_out.length > 0 && <Quiet style={{ display: "block" }}>Left out, not a column of an account: {one.result.left_out.join(", ")}</Quiet>}</>
        : one.message) },
    { title: "", align: "right", width: 130, render: (_, one) => (one.reasons ? <Button type="link" onClick={() => setRefused(one)}>See why</Button>
        : one.result && <Button type="link" onClick={() => onOpen(`accounts/${one.result.month}/${one.result.version}`)}>Open</Button>) },
  ];
  return (
    <Panel title="Work of today" flush>
      <Table rows={work} columns={columns} />
      {refused && <Refused one={refused} onClose={() => setRefused(null)} />}
    </Panel>
  );
}

// The versions of one month, newest first.
function Versions({ month, again, onOpen }) {
  const [rows, setRows] = useState();
  useEffect(() => {
    axios.get(`/api/accounts/months/${month}`).then((answer) => setRows(answer.data.versions), (failed) => { setRows([]); error(problem(failed)); });
  }, [month, again]);
  const columns = [
    { title: "Version", render: (_, one) => <span style={{ fontWeight: 500 }}>Version {one.version}</span> },
    { title: "State", render: (_, one) => (one.deleted ? <Tag color="red">Deleted</Tag> : <Tag color="green">Kept</Tag>) },
    { title: "Loaded", render: (_, one) => <>{dayjs(one.when).format("DD MMM YYYY HH:mm")} <Quiet>by {one.by}</Quiet></> },
    { title: "Rows", align: "right", render: (_, one) => number(one.rows) },
    { title: "Files", align: "right", render: (_, one) => number(one.files) },
    { title: "Warnings", align: "right", render: (_, one) => <Warnings count={one.warnings} /> },
    { title: "File names", render: (_, one) => <Quiet>{one.file_names.join(", ")}</Quiet> },
  ];
  return (
    <Panel flush>
      <Table rowKey="version" rows={rows} columns={columns} empty="No version of this month yet." onRow={clickable((one) => onOpen(`accounts/${month}/${one.version}`))} />
    </Panel>
  );
}

// The Customer accounts screen. The address says what is open: nothing, a month, or a month and a version.
export default function Accounts({ me, path, onOpen }) {
  const [month, version] = path;
  const [loading, setLoading] = useState(false);
  const [again, setAgain] = useState(0);
  const refresh = useCallback(() => setAgain((count) => count + 1), []);
  if (version) return <AccountRows key={`${month}/${version}`} month={month} version={version} onOpen={onOpen} />;
  return (
    <>
      <PageTitle title={month ? <><Back onClick={() => onOpen("accounts")} /> {monthName(month)}</> : "Customer accounts"}
                 note={month ? "Every version of this month, newest first. Click one to see its rows." : "The account files of the branches, month by month. Click a month to see its versions."}>
        {me.actions.includes("load") && <Button type="primary" icon={<UploadOutlined />} onClick={() => setLoading(true)}>Load a file</Button>}
      </PageTitle>
      {me.actions.includes("load") && <TodaysWork again={again} onFinished={refresh} onOpen={onOpen} />}
      {month ? <Versions month={month} again={again} onOpen={onOpen} /> : <Months again={again} onOpen={onOpen} />}
      {loading && <LoadFile month={month} onClose={() => setLoading(false)} onSent={refresh} />}
    </>
  );
}
