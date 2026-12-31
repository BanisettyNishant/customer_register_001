// The standard parts. Build every screen from these, so all screens look and behave the same.
// Each is a thin layer over antd with the house choices made once. A part that is missing: add it to CORE_GAPS.md.
import React from "react";
import * as antd from "antd";
import { ArrowDownOutlined, ArrowUpOutlined, DownloadOutlined, MinusOutlined, MoreOutlined, UploadOutlined } from "@ant-design/icons";
import axios from "axios";
import dayjs from "dayjs";
import "chart.js/auto";
import { Bar, Doughnut, Line } from "react-chartjs-2";
import { BRAND, thin } from "./brand.js";

export const Button = (props) => <antd.Button {...props} />;
export const TextField = ({ secret, ...props }) => (secret ? <antd.Input.Password {...props} /> : <antd.Input allowClear {...props} />);
export const Select = (props) => <antd.Select allowClear showSearch optionFilterProp="label" style={{ minWidth: 200 }} {...props} />;
export const DatePicker = (props) => <antd.DatePicker format="DD MMM YYYY" {...props} />;
export const DateRange = (props) => <antd.DatePicker.RangePicker format="DD MMM YYYY" {...props} />; // from a day to a day
// One day as a text, "2026-01-31", or "" for none.
export const DayField = ({ value, onChange, ...props }) => (
  <DatePicker value={value ? dayjs(value) : null} onChange={(picked) => onChange(picked ? picked.format("YYYY-MM-DD") : "")} {...props} />
);
// One month as a text, "2026-01", or "" for none.
export const MonthPick = ({ value, onChange, ...props }) => (
  <antd.DatePicker picker="month" format="MMMM YYYY" value={value ? dayjs(`${value}-01`) : null} onChange={(picked) => onChange(picked ? picked.format("YYYY-MM") : "")} {...props} />
);
// From a day to a day, as such texts; an end left empty is open. `onChange` gets the end that changed: { from } or { to }.
export const FromTo = ({ from, to, onChange, first, last, ...props }) => (
  <antd.Space.Compact {...props}>
    <DayField style={{ flex: 1, minWidth: 0 }} value={from} onChange={(day) => onChange({ from: day })} placeholder={first} />
    <DayField style={{ flex: 1, minWidth: 0 }} value={to} onChange={(day) => onChange({ to: day })} placeholder={last} />
  </antd.Space.Compact>
);
export const TextArea = (props) => <antd.Input.TextArea rows={4} showCount={!!props.maxLength} {...props} />; // a large text box
export const Checkbox = (props) => <antd.Checkbox {...props} />;

// How figures and days read on every screen. An empty value shows as a dash.
const figure = (value, options) => (value === null || value === undefined || value === "" ? "–" : Number(value).toLocaleString("en-IN", options));
export const number = (value, decimals = 0) => figure(value, { minimumFractionDigits: decimals, maximumFractionDigits: decimals });
export const money = (value, currency = "INR") => figure(value, { style: "currency", currency });
export const day = (value) => (value ? dayjs(value).format("DD MMM YYYY") : "–");
export const Tag = (props) => <antd.Tag variant="filled" style={{ fontWeight: 500 }} {...props} />;
export const Tooltip = (props) => <antd.Tooltip {...props} />;
// How far a piece of work is: a bar, and the step it is at.
export const Progress = ({ done, total, text }) => (
  <div style={{ maxWidth: 280 }}><antd.Progress size="small" percent={Math.round((100 * done) / total)} status="active" />{text && <Quiet>{text}</Quiet>}</div>
);
export const Loading = () => <div style={{ padding: 64, textAlign: "center" }}><antd.Spin size="large" /></div>;
export const Empty = ({ text = "Nothing here yet." }) => <antd.Empty image={antd.Empty.PRESENTED_IMAGE_SIMPLE} description={text} style={{ margin: "32px 0" }} />;
export const Quiet = (props) => <antd.Typography.Text type="secondary" {...props} />; // a quiet line of text

// The name to show for a user: the full name, or the login name with a capital.
export const nameOf = (user) => user.full_name || user.user_name.charAt(0).toUpperCase() + user.user_name.slice(1);

// A round badge with a person's initials.
export const Avatar = ({ name = "", size = 32 }) => (
  <antd.Avatar size={size} style={{ background: BRAND.primary, fontSize: size * 0.4, fontWeight: 500, flexShrink: 0 }}>
    {name.split(/[\s._]+/).map((word) => word[0]).join("").slice(0, 2).toUpperCase()}
  </antd.Avatar>
);

// A table of rows. `rows` undefined shows the loading sign, an empty list shows the empty view.
// `total`: how many rows there are in all. When the list was cut, the table says so: "Showing 5,000 of 8,000".
export const Table = ({ rows, empty, total, ...props }) => (
  <>
    <antd.Table rowKey="id" dataSource={rows} loading={rows === undefined}
                pagination={rows?.length > 20 ? { pageSize: 20, showSizeChanger: false, style: { marginRight: 20 } } : false}
                locale={{ emptyText: <Empty text={empty} /> }} {...props} />
    {rows && total > rows.length && <Quiet style={{ display: "block", padding: "12px 20px" }}>Showing {number(rows.length)} of {number(total)}. Narrow the list to see the rest.</Quiet>}
  </>
);

// The answer of core's `totals` as a table: totals = { columns, group_columns, rows }. Subtotals and the grand total are bold,
// group labels step in by level, figures stand on the right. Undefined shows the loading sign.
// `titles`: other headings for some columns, name -> heading. `pinned`: for a small box that scrolls; the headings and the grand
// total stay in sight, so the last row is never cut off.
export function TotalsTable({ totals, empty, titles = {}, pinned }) {
  const { columns = [], group_columns = [], rows } = totals || {};
  const depth = group_columns.length;
  const tree = (rows || []).some((row) => row.wekalp_level < depth); // subtotal rows are there, so a group shows under its parent
  const text = (value) => (value === null || value === undefined ? "(empty)" : String(value));
  const label = (row) => (row.wekalp_level === 0 ? "Total" : tree ? text(row[columns[row.wekalp_level - 1]]) : columns.slice(0, depth).map((name) => text(row[name])).join(" / "));
  const weight = (row) => (row.wekalp_level < depth || row.wekalp_level === 0 ? 600 : undefined);
  const figure = (value, decimals) => (typeof value === "string" && !Number.isFinite(Number(value)) ? value : number(value, decimals));
  const shown = [
    { title: columns.slice(0, depth).map((name) => titles[name] || name).join(" / "), key: "wekalp_label",
      render: (_, row) => <span style={{ paddingLeft: tree ? Math.max(row.wekalp_level - 1, 0) * 20 : 0, fontWeight: weight(row) }}>{label(row)}</span> },
    ...columns.slice(depth).map((name) => {
      const decimals = rows.some((row) => !Number.isInteger(Number(row[name] ?? 0))) ? 2 : 0;
      return { title: titles[name] || name, key: name, align: "right", render: (_, row) => <span style={{ fontWeight: weight(row) }}>{figure(row[name], decimals)}</span> };
    }),
  ];
  const hold = (edge) => ({ style: { position: "sticky", [edge]: 0, zIndex: 1, ...(edge === "bottom" && { background: "#fff", borderTop: `1px solid ${BRAND.line}` }) } });
  const held = pinned ? shown.map((one) => ({ ...one, onHeaderCell: () => hold("top"), onCell: (row) => (row.wekalp_level === 0 ? hold("bottom") : {}) })) : shown;
  return <Table rowKey="wekalp_row" rows={rows?.map((row, index) => ({ ...row, wekalp_row: index }))} columns={held} empty={empty} pagination={false} size={pinned && "small"} />;
}

// The facts of one record: names and values side by side. items: [{ label, value }].
export const Facts = ({ items, columns = 2 }) => (
  <antd.Descriptions column={columns} size="small" items={items.map((one, index) => ({ key: index, label: one.label, children: one.value ?? "–" }))} />
);

// A download button. `make` calls the backend, which answers with the id of the download (see `tracked` in backend/app/send.py).
// The file is then saved by the browser, a failure is said in words, and the download shows in the list in the menu.
// The versions of one definition, newest first: number, the day it takes effect, who made it. Shows no content.
export function DefinitionHistory({ kind, name }) {
  const [rows, setRows] = React.useState();
  React.useEffect(() => {
    axios.get(`/api/definitions/${encodeURIComponent(kind)}/${encodeURIComponent(name)}/history`).then((answer) => setRows(answer.data.versions), () => setRows([]));
  }, [kind, name]);
  const columns = [
    { title: "Version", dataIndex: "version", width: 90 },
    { title: "In force from", render: (_, one) => day(one.effective_date) },
    { title: "Made by", render: (_, one) => <>{one.by || "–"} <Quiet style={{ fontSize: 12 }}>{dayjs(one.when).format("DD MMM YYYY HH:mm")}</Quiet></> },
    { title: "Note", dataIndex: "note" },
  ];
  return <Table rows={rows} columns={columns} rowKey="version" empty="No version yet." />;
}

export function Download({ make, text = "Download", ...props }) {
  const [busy, setBusy] = React.useState(false);
  const run = () => {
    setBusy(true);
    make().then((answer) => { window.location.assign(`/api/downloads/${answer.data.id}/file`); }, (failed) => error(problem(failed)))
      .finally(() => setBusy(false));
  };
  return <antd.Button icon={<DownloadOutlined />} loading={busy} onClick={run} {...props}>{text}</antd.Button>;
}

// A download that is made behind, for a file that may be large. `make` starts it and answers with the id of the work; `state` asks
// how the work with that id stands: { status, message, download, cut }, `cut` in words when the file holds fewer rows than there are. The file is saved when it is ready, also from another screen.
export function DownloadBehind({ make, state, text = "Download", ...props }) {
  const [busy, setBusy] = React.useState(false);
  const run = async () => {
    setBusy(true);
    try {
      const { job } = (await make()).data;
      success("The file is being made. You can go on working: it is saved when it is ready.");
      let now;
      do {
        await new Promise((next) => { setTimeout(next, 1000); });
        now = await state(job);
      } while (["queued", "running"].includes(now?.status));
      if (now?.status === "completed") {
        window.location.assign(`/api/downloads/${now.download}/file`);
        if (now.cut) notice("The file does not hold everything", now.cut);
      } else error(now?.message || "The file could not be made.");
    } catch (failed) {
      error(problem(failed));
    } finally {
      setBusy(false);
    }
  };
  return <antd.Button icon={<DownloadOutlined />} loading={busy} onClick={run} {...props}>{text}</antd.Button>;
}

// One of a few choices, each with a line that explains it. options: [{ value, label, note }].
export const Choice = ({ options, onChange, ...props }) => (
  <antd.Radio.Group onChange={(event) => onChange(event.target.value)} {...props}>
    {options.map((one) => (
      <antd.Radio key={one.value} value={one.value} style={{ display: "flex", marginBottom: 8 }}>{one.label}{one.note && <Quiet style={{ display: "block" }}>{one.note}</Quiet>}</antd.Radio>
    ))}
  </antd.Radio.Group>
);

// The top of a screen: its title on the left, its action buttons on the right.
export const PageTitle = ({ title, note, children }) => (
  <div style={{ display: "flex", alignItems: "flex-end", justifyContent: "space-between", gap: 16, marginBottom: 24 }}>
    <div>
      <antd.Typography.Title level={3} style={{ margin: 0, fontSize: 24, fontWeight: 600, letterSpacing: -0.2 }}>{title}</antd.Typography.Title>
      {note && <Quiet style={{ display: "block", marginTop: 4 }}>{note}</Quiet>}
    </div>
    <antd.Space>{children}</antd.Space>
  </div>
);

// A white block of a screen, with an optional title and `extra` on its right. `flush` lets a table reach the edges.
export const Panel = ({ flush, style, ...props }) => (
  <antd.Card variant="borderless" style={{ marginBottom: 24, boxShadow: BRAND.shadow, border: `1px solid ${BRAND.line}`, overflow: "hidden", ...style }}
             styles={flush ? { body: { padding: 0 } } : undefined} {...props} />
);

// A popup over the screen. Put a form or a text inside.
export const Popup = ({ onClose, ...props }) => <antd.Modal footer={null} destroyOnHidden onCancel={onClose} width={440} {...props} />;

// "Are you sure?" before something that is hard to undo. `then` runs on yes.
export const confirm = (title, then, text) => antd.Modal.confirm({ title, content: text, okText: "Yes", cancelText: "No", onOk: then });

// Short messages at the top of the screen.
export const success = (text) => antd.message.success(text);
export const error = (text) => antd.message.error(text);

// A notice in the corner for news the user should not miss. It goes away by itself after a few seconds.
export const notice = (title, text) => antd.notification.info({ title, description: text, placement: "topRight", duration: 8 });

// A line of news inside a screen. type: info, success, warning or error.
export const Note = ({ type = "info", text, ...props }) => <antd.Alert type={type} showIcon title={text} style={{ marginBottom: 24 }} {...props} />;

// Tabs across the top of a screen. items: [{ key, label }].
export const Tabs = (props) => <antd.Tabs style={{ marginBottom: 8 }} {...props} />;

export const NumberField = (props) => <antd.InputNumber style={{ width: "100%" }} {...props} />;

// A count beside a word, for example the fixes that wait.
export const Count = ({ count, children }) => <antd.Badge count={count} size="small" offset={[10, 0]}>{children}</antd.Badge>;

// Picks one file from the user's machine. `onPick` gets the file, or nothing when it was taken away.
export const FilePick = ({ onPick, text = "Choose a file", accept }) => (
  <antd.Upload accept={accept} maxCount={1} beforeUpload={(file) => { onPick(file); return false; }} onRemove={() => onPick(null)}>
    <antd.Button icon={<UploadOutlined />}>{text}</antd.Button>
  </antd.Upload>
);

// A small menu behind three dots, or behind `children`. items: [{ key, label, onClick, danger }].
export const Menu = ({ items, children }) => (
  <antd.Dropdown menu={{ items }} trigger={["click"]}>{children || <antd.Button type="text" size="small" icon={<MoreOutlined />} />}</antd.Dropdown>
);

// One figure with its name, for the top of a screen. `children` sit under the figure, `extra` on the right of the name.
// `change`: the change against the point before, in per cent. It shows as an arrow up, down or flat beside the figure.
// `attention`: an orange outline, for a figure the user should look at.
export const Stat = ({ title, value, change, extra, attention, children, style }) => {
  const [colour, arrow] = change > 0 ? ["#16a34a", <ArrowUpOutlined />] : change < 0 ? ["#dc2626", <ArrowDownOutlined />] : [BRAND.soft, <MinusOutlined />];
  return (
    <Panel style={{ marginBottom: 0, ...(attention && { border: `2px solid ${BRAND.attention}` }), ...style }}>
      <div style={{ display: "flex", justifyContent: "space-between", gap: 8 }}><Quiet>{title}</Quiet>{extra}</div>
      <div style={{ fontSize: 24, fontWeight: 500, margin: "4px 0 8px" }}>
        {value}
        {change !== undefined && change !== null && <span style={{ fontSize: 13, color: colour, marginLeft: 10 }}>{arrow} {number(Math.abs(change), 1)}%</span>}
      </div>
      {children}
    </Panel>
  );
};

// A row of Stats, or of any panels of the same size.
export const Tiles = ({ children }) => (
  <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))", gap: 24, marginBottom: 24 }}>{children}</div>
);

// The charts. labels: the points along the bottom, or the slices. series: [{ title, values }]. Colours come from the brand,
// in a fixed order; a chart with more parts than brand colours goes on with lighter shades of them.
const SHADES = [1, 0.6, 0.35].flatMap((share) => BRAND.series.map((colour) => thin(colour, share)));
const chart = (legend, scales) => ({
  responsive: true, maintainAspectRatio: false, scales,
  plugins: { legend: { display: legend, position: "bottom", labels: { usePointStyle: true, boxHeight: 7, color: BRAND.soft } } },
});
const AXES = { x: { grid: { display: false }, ticks: { color: BRAND.soft } }, y: { beginAtZero: true, border: { display: false }, grid: { color: BRAND.line }, ticks: { color: BRAND.soft } } };
const sets = (series, look) => series.map((one, place) => ({ label: one.title, data: one.values, ...look(SHADES[place % SHADES.length]) }));

// A line chart, at most three lines.
export const LineChart = ({ labels, series, height = 240 }) => (
  <div style={{ height }}>
    <Line options={chart(series.length > 1, AXES)}
          data={{ labels, datasets: sets(series, (colour) => ({ borderColor: colour, backgroundColor: colour, borderWidth: 2, tension: 0.25, pointRadius: 3 })) }} />
  </div>
);

// A bar chart: one bar per label, or one beside the other for several series.
export const BarChart = ({ labels, series, height = 240 }) => (
  <div style={{ height }}>
    <Bar options={chart(series.length > 1, AXES)} data={{ labels, datasets: sets(series, (colour) => ({ backgroundColor: colour, borderRadius: 4, maxBarThickness: 48 })) }} />
  </div>
);

// A ring of shares. labels and values: one slice each.
export const Donut = ({ labels, values, height = 240 }) => (
  <div style={{ height }}>
    <Doughnut options={{ ...chart(true), cutout: "62%" }}
              data={{ labels, datasets: [{ data: values, backgroundColor: labels.map((_, place) => SHADES[place % SHADES.length]), borderWidth: 2 }] }} />
  </div>
);

// A small trend line with no axes, for under a figure.
export const Spark = ({ values, height = 36 }) => (
  <div style={{ height }}>
    <Line options={{ ...chart(false, { x: { display: false }, y: { display: false } }), events: [], layout: { padding: 2 } }}
          data={{ labels: values.map((_, at) => at), datasets: [{ data: values, borderColor: BRAND.series[0], borderWidth: 2, tension: 0.3, pointRadius: 0 }] }} />
  </div>
);

// What the backend said went wrong, as words for the user.
export const problem = (failed) => failed.response?.data?.detail || "Something went wrong. Try again.";
