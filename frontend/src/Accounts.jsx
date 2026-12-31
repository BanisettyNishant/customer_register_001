import React, { useCallback, useEffect, useRef, useState } from "react";
import { Form, Space } from "antd";
import { ArrowLeftOutlined, SwapOutlined, UploadOutlined } from "@ant-design/icons";
import axios from "axios";
import dayjs from "dayjs";
import AccountRows from "./AccountRows.jsx";
import Compare from "./Compare.jsx";
import { Button, Choice, Download, FilePick, MonthPick, Note, PageTitle, Panel, Popup, Progress, Quiet, Table, Tag, TextArea, confirm, error, number, problem, success } from "./parts.jsx";

export const monthName = (month) => dayjs(`${month}-01`).format("MMMM YYYY");
export const Back = ({ onClick }) => <Button type="text" icon={<ArrowLeftOutlined />} onClick={onClick} aria-label="Back" />;
export const Warnings = ({ count }) => (count ? <Tag color="gold">{number(count)}</Tag> : <Quiet>0</Quiet>);
// How a download that is made behind stands, for the DownloadBehind part.
export const downloadState = (job) => axios.get("/api/jobs").then((answer) => {
  const one = answer.data.jobs.find((work) => work.id === job);
  return one && { ...one, download: one.result?.download, cut: one.result?.of > one.result?.rows && cutTo(one.result) };
});
const cutTo = (result) => `The first ${number(result.rows)} of ${number(result.of)} rows`;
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
    { title: "Rows, whole version", align: "right", render: latest((version) => number(version.rows)) },
    { title: "Warnings, whole version", align: "right", render: latest((version) => <Warnings count={version.warnings} />) },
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
  const [late, setLate] = useState(false);
  const [file, setFile] = useState(null);
  const [picked, setPicked] = useState(month || "");
  const [busy, setBusy] = useState(false);
  const send = () => {
    const body = new FormData();
    body.append("month", picked);
    body.append("late", late);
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
        <Form.Item label="What to do with it">
          <Choice value={late} onChange={setLate} options={[
            { value: false, label: "Keep it as a new version", note: "Earlier versions of the month stay." },
            { value: true, label: "Add its rows to the latest version", note: "For a branch that sent late." }]} />
        </Form.Item>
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
      <Note type="error" text="The file was refused. Nothing of it was kept, and the versions of the month stay as they were." />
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

// The user's loads and downloads of today with their state. Read again every two seconds while one of them is not finished.
function TodaysWork({ again, onFinished, onOpen }) {
  const [work, setWork] = useState([]);
  const [refused, setRefused] = useState(null);
  const [all, setAll] = useState(false); // the three newest are shown first, so the versions below stay in sight
  const open = useRef(0); // how many were not finished at the last look
  useEffect(() => {
    let timer;
    let gone = false;
    let told = false; // a failed look is told once, not at every try
    const look = () => axios.get("/api/accounts/work").then((answer) => {
      if (gone) return;
      told = false;
      const going = answer.data.work.filter((one) => ["queued", "running"].includes(one.status)).length;
      if (going < open.current) onFinished();
      open.current = going;
      setWork(answer.data.work);
      if (going) timer = setTimeout(look, 2000);
    }, (failed) => {
      if (gone) return;
      if (!told) error(problem(failed));
      told = true;
      timer = setTimeout(look, 5000);
    });
    look();
    return () => { gone = true; clearTimeout(timer); };
  }, [again, onFinished]);
  if (!work.length) return null;
  const columns = [
    { title: "Work", render: (_, one) => <><div style={{ fontWeight: 500 }}>{one.title}</div><Quiet>{dayjs(one.when).format("HH:mm")}</Quiet></> },
    { title: "State", width: 130, render: (_, one) => <Tag color={STATES[one.status][0]}>{one.reasons ? "Refused" : one.kind === "account_download" && one.status === "completed" ? "Ready" : STATES[one.status][1]}</Tag> },
    { title: "How far", render: (_, one) => (one.status === "running" ? <Progress done={one.done} total={one.total} text={one.step} />
        : one.reasons ? `${number(one.reasons.length)} ${one.reasons.length === 1 ? "reason" : "reasons"}`
        : one.result?.download ? (one.result.of > one.result.rows ? cutTo(one.result) : `${number(one.result.rows)} rows`)
        : one.result ? <>{number(one.result.rows)} rows {one.result.late ? "added to" : "as"} version {one.result.version}
            {one.result.left_out.length > 0 && <Quiet style={{ display: "block" }}>Left out, not a column of an account: {one.result.left_out.join(", ")}</Quiet>}</>
        : one.message) },
    { title: "", align: "right", width: 130, render: (_, one) => (one.reasons ? <Button type="link" onClick={() => setRefused(one)}>See why</Button>
        : one.result?.download ? <Button type="link" href={`/api/downloads/${one.result.download}/file`}>Save</Button>
        : one.result && <Button type="link" onClick={() => onOpen(`accounts/${one.result.month}/${one.result.version}`)}>Open</Button>) },
  ];
  return (
    <Panel title="Work of today" flush>
      <Table rows={all ? work : work.slice(0, 3)} columns={columns} />
      {work.length > 3 && <Button type="link" onClick={() => setAll(!all)}>{all ? "Show the newest only" : `Show all ${work.length}`}</Button>}
      {refused && <Refused one={refused} onClose={() => setRefused(null)} />}
    </Panel>
  );
}

// Asks for the reason, then deletes a version. It can be restored.
function DeleteVersion({ month, version, onClose, onDone }) {
  const [reason, setReason] = useState("");
  const send = () => axios.post(`/api/accounts/months/${month}/versions/${version}/delete`, { reason }).then(
    () => { success(`Version ${version} is deleted.`); onDone(); onClose(); }, (failed) => error(problem(failed)));
  return (
    <Popup title={`Delete version ${version} of ${monthName(month)}`} open onClose={onClose}>
      <Form layout="vertical" onFinish={send}>
        <Quiet style={{ display: "block", marginBottom: 16 }}>The version stays on the list, marked as deleted, and can be restored.</Quiet>
        <Form.Item label="Reason">
          <TextArea value={reason} maxLength={500} autoFocus onChange={(event) => setReason(event.target.value)} />
        </Form.Item>
        <Button type="primary" danger htmlType="submit" block disabled={!reason.trim()}>Delete</Button>
      </Form>
    </Popup>
  );
}

// The versions of one month, newest first.
function Versions({ me, month, again, onOpen, onChanged }) {
  const [deleting, setDeleting] = useState(null);
  const [rows, setRows] = useState();
  useEffect(() => {
    axios.get(`/api/accounts/months/${month}`).then((answer) => setRows(answer.data.versions), (failed) => { setRows([]); error(problem(failed)); });
  }, [month, again]);
  const restore = (one) => confirm(`Restore version ${one.version}?`, () => axios.post(`/api/accounts/months/${month}/versions/${one.version}/restore`).then(
    () => { success(`Version ${one.version} is restored.`); onChanged(); }, (failed) => error(problem(failed))), "It comes back under the same number.");
  const columns = [
    { title: "Version", render: (_, one) => <span style={{ fontWeight: 500 }}>Version {one.version}</span> },
    { title: "State", render: (_, one) => (one.deleted ? <><Tag color="red">Deleted</Tag><Quiet>{one.reason} (by {one.deleted_by})</Quiet></> : <Tag color="green">Kept</Tag>) },
    { title: "Loaded", render: (_, one) => <>{dayjs(one.when).format("DD MMM YYYY HH:mm")} <Quiet>by {one.by}</Quiet></> },
    { title: "Rows, whole version", align: "right", render: (_, one) => number(one.rows) },
    { title: "Files", align: "right", render: (_, one) => number(one.files) },
    { title: "Warnings, whole version", align: "right", render: (_, one) => <Warnings count={one.warnings} /> },
    { title: "File names", render: (_, one) => <Quiet>{one.file_names.join(", ")}</Quiet> },
    { title: "", align: "right", onCell: () => ({ onClick: (event) => event.stopPropagation(), style: { cursor: "default" } }), render: (_, one) => (one.deleted
        ? me.actions.includes("restore_version") && <Button type="link" onClick={() => restore(one)}>Restore</Button>
        : me.actions.includes("delete_version") && <Button type="link" danger onClick={() => setDeleting(one)}>Delete</Button>) },
  ];
  return (
    <Panel flush>
      <Table rowKey="version" rows={rows} columns={columns} empty="No version of this month yet." onRow={clickable((one) => onOpen(`accounts/${month}/${one.version}`))} />
      {deleting && <DeleteVersion month={month} version={deleting.version} onClose={() => setDeleting(null)} onDone={onChanged} />}
    </Panel>
  );
}

// The Customer accounts screen. The address says what is open: nothing, a month, a month and a version, or a comparison.
export default function Accounts({ me, path, onOpen }) {
  const [month, version] = path;
  const [loading, setLoading] = useState(false);
  const [again, setAgain] = useState(0);
  const refresh = useCallback(() => setAgain((count) => count + 1), []);
  if (month === "compare") return <Compare path={path.slice(1)} onOpen={onOpen} />;
  if (version) return <AccountRows key={`${month}/${version}`} me={me} month={month} version={version} onOpen={onOpen} />;
  return (
    <>
      <PageTitle title={month ? <><Back onClick={() => onOpen("accounts")} /> {monthName(month)}</> : "Customer accounts"}
                 note={month ? "Every version of this month, newest first. Click one to see its rows." : "The account files of the branches, month by month. Click a month to see its versions."}>
        <Button icon={<SwapOutlined />} onClick={() => onOpen("accounts/compare")}>Compare</Button>
        {me.actions.includes("load") && <Button type="primary" icon={<UploadOutlined />} onClick={() => setLoading(true)}>Load a file</Button>}
      </PageTitle>
      <TodaysWork again={again} onFinished={refresh} onOpen={onOpen} />
      {month ? <Versions me={me} month={month} again={again} onOpen={onOpen} onChanged={refresh} /> : <Months again={again} onOpen={onOpen} />}
      {loading && <LoadFile month={month} onClose={() => setLoading(false)} onSent={refresh} />}
    </>
  );
}
