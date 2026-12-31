// The frame around every screen: a dark menu on the left with the logo, the screens and the user. Ready-made.
import React, { useEffect, useState } from "react";
import { BellOutlined, ClockCircleOutlined, DownloadOutlined, LogoutOutlined, MenuFoldOutlined, MenuUnfoldOutlined } from "@ant-design/icons";
import axios from "axios";
import dayjs from "dayjs";
import { BRAND, THEME } from "./brand.js";
import { Avatar, Count, Empty, Popup, Quiet, Table, Tag, Tooltip, nameOf, number } from "./parts.jsx";

// The user's own downloads with their status, newest first. Read again every few seconds while it is open.
function Downloads({ onClose }) {
  const [rows, setRows] = useState();
  useEffect(() => {
    const load = () => axios.get("/api/downloads").then((answer) => setRows(answer.data.downloads), () => setRows([]));
    load();
    const timer = setInterval(load, 4000);
    return () => clearInterval(timer);
  }, []);
  const colours = { preparing: "gold", ready: "green", failed: "red" };
  const columns = [
    { title: "Download", render: (_, one) => <><div style={{ fontWeight: 500 }}>{one.title}</div><Quiet style={{ fontSize: 12 }}>{dayjs(one.when).format("DD MMM YYYY HH:mm")}{one.rows !== null && ` · ${number(one.rows)} rows`}</Quiet></> },
    { title: "Status", render: (_, one) => <Tooltip title={one.message}><Tag color={colours[one.status]}>{one.status}</Tag></Tooltip> },
    { title: "", align: "right", render: (_, one) => one.status === "ready" && <a href={`/api/downloads/${one.id}/file`}>Save again</a> },
  ];
  return (
    <Popup title="Downloads" open width={640} onClose={onClose}>
      <Table rows={rows} columns={columns} empty="No download yet." />
    </Popup>
  );
}

// The user's own background work with its status, newest first. Waiting work can be cancelled.
function Jobs({ onClose }) {
  const [rows, setRows] = useState();
  const load = () => axios.get("/api/jobs").then((answer) => setRows(answer.data.jobs), () => setRows([]));
  useEffect(() => {
    load();
    const timer = setInterval(load, 4000);
    return () => clearInterval(timer);
  }, []);
  const colours = { queued: "default", running: "gold", completed: "green", failed: "red", cancelled: "default", timed_out: "red" };
  const columns = [
    { title: "Work", render: (_, one) => <><div style={{ fontWeight: 500 }}>{one.title}</div><Quiet style={{ fontSize: 12 }}>{dayjs(one.when).format("DD MMM YYYY HH:mm")}{one.total ? ` · ${number(one.done || 0)} of ${number(one.total)}` : ""}</Quiet></> },
    { title: "Status", render: (_, one) => <Tooltip title={one.message}><Tag color={colours[one.status]}>{one.status.replace("_", " ")}</Tag></Tooltip> },
    { title: "", align: "right", render: (_, one) => one.status === "queued" && <a onClick={() => axios.post(`/api/jobs/${one.id}/cancel`).then(load, load)}>Cancel</a> },
  ];
  return (
    <Popup title="Background work" open width={640} onClose={onClose}>
      <Table rows={rows} columns={columns} empty="No background work yet." />
    </Popup>
  );
}

// The user's own messages, newest first. Opening the list marks them as read.
function Messages({ messages, onClose }) {
  useEffect(() => { axios.post("/api/notifications/read"); }, []);
  return (
    <Popup title="Messages" open width={520} onClose={onClose}>
      {messages.length === 0 && <Empty text="No message yet." />}
      {messages.map((one) => (
        <div key={one.id} style={{ padding: "10px 0", borderBottom: `1px solid ${BRAND.line || "#f0f0f0"}` }}>
          <div style={{ fontWeight: one.read ? 400 : 600 }}>{one.title}</div>
          {one.text && <div>{one.text}</div>}
          <Quiet style={{ fontSize: 12 }}>{dayjs(one.when).format("DD MMM YYYY HH:mm")}</Quiet>
        </div>
      ))}
    </Popup>
  );
}

function Entry({ wide, active, icon, label, note, onClick }) {
  const [over, setOver] = useState(false);
  const style = {
    display: "flex", alignItems: "center", gap: 12, minHeight: 40, width: "calc(100% - 24px)", margin: "2px 12px", padding: wide ? "6px 12px" : 0,
    justifyContent: wide ? "flex-start" : "center", border: 0, borderRadius: 8, cursor: "pointer", fontFamily: "inherit", fontSize: 14,
    textAlign: "left", fontWeight: active ? 500 : 400, transition: "background 0.15s, color 0.15s",
    color: active || over ? "#fff" : BRAND.railText, background: active ? BRAND.primary : over ? BRAND.railHover : "transparent",
  };
  const button = (
    <button style={style} onClick={onClick} onMouseEnter={() => setOver(true)} onMouseLeave={() => setOver(false)}>
      <span style={{ fontSize: 17, display: "flex" }}>{icon}</span>
      {wide && <span style={{ lineHeight: 1.3, minWidth: 0 }}>{label}{note && <span style={{ display: "block", fontSize: 12, opacity: 0.65 }}>{note}</span>}</span>}
    </button>
  );
  return wide ? button : <Tooltip title={label} placement="right">{button}</Tooltip>;
}

// entries: [{ name, label, icon, group }], already limited to what the user may open. Entries with the same `group`
// that follow each other sit under that heading.
export default function Shell({ title, core, me, entries, current, onOpen, onPassword, onLogout, children }) {
  const [wide, setWide] = useState(true);
  const [downloads, setDownloads] = useState(false);
  const [jobs, setJobs] = useState(false);
  const [bell, setBell] = useState({ on: false, unread: 0, messages: [] });  // the bell shows once the app names an event
  const [messages, setMessages] = useState(false);
  useEffect(() => {
    const load = () => axios.get("/api/notifications").then((answer) => setBell(answer.data), () => {});
    load();
    const timer = setInterval(load, 30000);
    return () => clearInterval(timer);
  }, [messages]);
  const name = nameOf(me);
  const line = <div style={{ borderTop: `1px solid ${BRAND.railHover}`, margin: "8px 12px" }} />;
  return (
    <div style={{ display: "flex", minHeight: "100vh", background: BRAND.page, fontFamily: THEME.token.fontFamily }}>
      <div style={{ width: wide ? 232 : 64, background: BRAND.rail, display: "flex", flexDirection: "column", transition: "width 0.15s",
                    flexShrink: 0, position: "sticky", top: 0, height: "100vh" }}>
        <div style={{ height: wide ? 96 : 64, display: "flex", flexDirection: "column", alignItems: wide ? "flex-start" : "center", gap: 8, padding: wide ? "0 24px" : 0, justifyContent: "center" }}>
          <img src={BRAND.logoOnDark} alt={BRAND.name} style={{ height: wide ? 36 : 14 }} />
          {wide && <span style={{ color: "#fff", fontSize: 16, fontWeight: 500, textTransform: "capitalize", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{title}</span>}
        </div>
        {line}
        <div style={{ flex: 1, overflowY: "auto" }}>
          {entries.map((entry, index) => (
            <React.Fragment key={entry.name}>
              {entry.group !== entries[index - 1]?.group && (wide && entry.group
                ? <div style={{ margin: "16px 24px 6px", fontSize: 11, fontWeight: 500, letterSpacing: 0.8, textTransform: "uppercase", color: BRAND.railText, opacity: 0.7 }}>{entry.group}</div>
                : index > 0 && line)}
              <Entry wide={wide} active={entry.name === current} icon={entry.icon} label={entry.label} onClick={() => onOpen(entry.name)} />
            </React.Fragment>
          ))}
        </div>
        <Entry wide={wide} icon={wide ? <MenuFoldOutlined /> : <MenuUnfoldOutlined />} label={wide ? "Narrow the menu" : "Widen the menu"} onClick={() => setWide(!wide)} />
        {bell.on && <Entry wide={wide} icon={<Count count={bell.unread}><BellOutlined style={{ color: "inherit" }} /></Count>} label="Messages" onClick={() => setMessages(true)} />}
        {messages && <Messages messages={bell.messages} onClose={() => setMessages(false)} />}
        <Entry wide={wide} icon={<DownloadOutlined />} label="Downloads" onClick={() => setDownloads(true)} />
        {downloads && <Downloads onClose={() => setDownloads(false)} />}
        <Entry wide={wide} icon={<ClockCircleOutlined />} label="Background work" onClick={() => setJobs(true)} />
        {jobs && <Jobs onClose={() => setJobs(false)} />}
        {line}
        <Entry wide={wide} icon={<Avatar name={name} size={28} />} label={name} note="Change password" onClick={onPassword} />
        <Entry wide={wide} icon={<LogoutOutlined />} label="Log out" onClick={onLogout} />
        <div style={{ minHeight: 12, padding: wide && core ? "4px 0 12px 24px" : 0, fontSize: 11, color: BRAND.railText, opacity: 0.7 }}>{wide && core && `Core ${core}`}</div>
      </div>
      <div style={{ flex: 1, minWidth: 0, padding: "32px 40px" }}><div style={{ maxWidth: BRAND.pageWidth }}>{children}</div></div>
    </div>
  );
}
