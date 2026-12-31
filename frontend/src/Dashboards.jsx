import React, { useEffect, useState } from "react";
import { Form, Space, Switch } from "antd";
import axios from "axios";
import dayjs from "dayjs";
import {
  BarChart, Button, Checkbox, DatePicker, DayField, Donut, Empty, FromTo, LineChart, Loading, Menu, Note, NumberField, PageTitle, Panel, Popup, Quiet, Select, Spark,
  Stat, Tabs, TextField, TotalsTable, confirm, day as written, error, number, problem, success,
} from "./parts.jsx";

const API = "/api/dashboards";
const required = [{ required: true, message: "Please fill this in." }];
// A card's size on the grid of 12 columns: how many columns wide and how many rows high.
const SIZES = { sm: ["Small", 3, 1], md: ["Medium", 6, 2], lg: ["Large", 8, 2], xl: ["Full width", 12, 3] };
const ROW = 168, GAP = 16, HALF = { minWidth: 0, flex: 1 };
const FIGURES = { sum: "Sum", average: "Average", min: "Smallest", max: "Largest", count: "Count", count_distinct: "Count of different values" };
const FIGURES_FOR = { number: Object.keys(FIGURES), date: ["min", "max", "count", "count_distinct"], text: ["count", "count_distinct"] };
const PERIODS = { "": "Each day", month: "By month", quarter: "By quarter", year: "By year" };
const KINDS = { figure: "One figure", bar: "Bars", line: "Line", donut: "Ring", table: "Table" };
const ORDERS = { "": "In the order of the names", down: "Largest first", up: "Smallest first" };
const ORDERED = ["bar", "table"]; // a line keeps the order of its dates
const DATED = { name: "wekalp_date", label: "Date of the data", type: "date" }; // with a range of dates: the date each row belongs to
const DATED_TITLES = Object.fromEntries(["", "_month", "_quarter", "_year"].map((period) => [DATED.name + period, DATED.label])); // its headings in a table
const PAGE_DATE = "{business_date}"; // filled in with the date picked on the page when the card is shown
const picker = (value, onChange, more) => <DayField style={HALF} value={value} onChange={onChange} {...more} />;
const choices = (names) => Object.entries(names).map(([value, label]) => ({ value, label }));
const send = (request, done) => request.then((answer) => { if (done) success(done); return answer.data; }, (failed) => { error(problem(failed)); });

// Where every card sits: the cards in their order, each put into the first free place of the grid.
function placed(cards) {
  const taken = new Set(), spots = {};
  for (const card of cards) {
    const [, w, h] = SIZES[card.size];
    for (let y = 0; !spots[card.id]; y += 1) {
      for (let x = 0; x + w <= 12 && !spots[card.id]; x += 1) {
        const cells = Array.from({ length: w * h }, (_, at) => `${x + (at % w)},${y + Math.floor(at / w)}`);
        if (cells.every((cell) => !taken.has(cell))) { cells.forEach((cell) => taken.add(cell)); spots[card.id] = { x, y, w, h }; }
      }
    }
  }
  return spots;
}
const far = { x: 99, y: 9999 }; // a card that was never placed comes last
const inOrder = (cards) => [...cards].sort((a, b) => ((a.position || far).y - (b.position || far).y) || ((a.position || far).x - (b.position || far).x));

// One filter of the popup in core's words. Several values: one of them. From and to: between them.
const filterOf = ({ column, values, low, high }) => {
  const [from, to] = [low, high].map((one) => (one === "" || one == null ? null : one));
  if (values?.length) return [column, "in", values];
  if (from !== null && to !== null) return [column, "between", [from, to]];
  return from !== null ? [column, ">=", from] : to !== null ? [column, "<=", to] : null;
};
// What a card asks, from the choices of the popup. The business date is filled in when the card is shown.
function asked({ table, column, figure, group, period, show_as, compare, trend, dates, from, to, filters, order, first }) {
  const ranged = dates === "range", kept = filters.map(filterOf).filter(Boolean), only = kept.length ? { filters: kept } : {};
  const base = { table, ...(ranged ? { from: from || null, to: to || PAGE_DATE } : { date: PAGE_DATE }) };
  if (show_as === "figure" && !ranged) return { kind: "trend", query: { ...base, column: column || null, figure, points: trend ? 6 : compare ? 2 : 1, ...only } };
  const sorted = group && ORDERED.includes(show_as) && (order || first)
    ? { order: { by: order ? (column ? `${figure}_${column}` : "count") : (period ? `${group}_${period}` : group), direction: order || "up", ...(first ? { first } : {}) } } : {};
  return { kind: "totals", query: { ...base, request: { group_by: group ? [period ? [group, period] : group] : [], values: [[column || null, figure]], ...only, ...sorted } } };
}
// And back: the choices of a card that is being changed.
function choicesOf(card) {
  const { table, column, figure, request, from, to } = card.query;
  const [group, period] = [request?.group_by[0]].flat();
  const [totalled, how] = request ? request.values[0] : [column, figure];
  const filters = (request?.filters || card.query.filters || []).map(([name, sign, value]) => ({
    column: name, ...(sign === "in" ? { values: value } : sign === "between" ? { low: value[0], high: value[1] } : sign === ">=" ? { low: value } : { high: value }) }));
  const order = request?.order;
  return { table, column: totalled || "", figure: how, group: group || "", period: period || "", show_as: card.show_as, compare: card.compare, trend: card.trend,
           title: card.title, dates: "from" in card.query || "to" in card.query ? "range" : "one", from: from || "", to: !to || to === PAGE_DATE ? "" : to,
           filters, order: order && order.by !== (period ? `${group}_${period}` : group) ? order.direction : "", first: order?.first ?? null };
}

// The answer of a card, drawn the way the card asks.
function Shown({ card, answer }) {
  if (!answer) return <Loading />;
  if (answer.state === "refused") return <Empty text="You may not see this data. Ask an admin for access." />;
  if (answer.state === "empty") return <Empty text={answer.reason} />;
  if (answer.state === "error") return <Note type="warning" text={`${answer.reason.startsWith("This card") ? "" : "This card could not be worked out. "}${answer.reason}`} style={{ margin: 0 }} />;
  const { result } = answer;
  if ((card.kind === "trend") !== !!result.points) return <Loading />; // the answer of the choice before, while the new one is on its way
  if (card.show_as === "figure") return card.trend && result.points?.length > 1 ? <Spark values={result.points.map((one) => Number(one.value))} /> : null;
  if (card.show_as === "table") return <div style={{ overflow: "auto", height: "100%" }}><TotalsTable pinned totals={result} titles={DATED_TITLES} /></div>;
  const depth = result.group_columns.length, value = result.columns.at(-1);
  const rows = result.rows.filter((row) => row.wekalp_level === depth);
  const labels = rows.map((row) => String(row[result.group_columns[0]] ?? "(empty)")), values = rows.map((row) => Number(row[value]));
  const Chart = { bar: BarChart, line: LineChart }[card.show_as];
  return Chart ? <Chart labels={labels} series={[{ title: card.title, values }]} height="100%" /> : <Donut labels={labels} values={values} height="100%" />;
}
const figureOf = (card, answer) => {
  if (answer?.state !== "ok") return { value: answer ? "–" : "" };
  const { points, rows, columns } = answer.result; // a figure of one date comes as points, a figure over a range as one row
  const last = points ? points.at(-1) : { value: rows.at(-1)?.[columns.at(-1)] };
  return { value: last.value == null ? "–" : number(last.value, Number.isInteger(Number(last.value)) ? 0 : 2), change: card.compare && points ? last.change_pct : undefined };
};
// The quiet line under a card: which data it shows. It says so plainly when that is not the date picked on the page,
// and when only the first groups are shown.
function Foot({ from, picked, result }) {
  if (!from) return null;
  const days = from.dates, one = days ? days.at(-1) : from;
  const groups = result?.rows?.filter((row) => row.wekalp_level === result.group_columns.length).length;
  const which = days
    ? `${written(days[0].data_date)} to ${written(one.data_date)} · ${days.length} ${days.length === 1 ? "date" : "dates"} of data · ${from.table}`
    : `data of ${written(one.data_date)} · ${from.table} · data version ${one.data_version}${one.definition_version ? ` · definition version ${one.definition_version}` : ""}`;
  const line = { fontSize: 12, marginTop: 8, display: "-webkit-box", WebkitBoxOrient: "vertical", WebkitLineClamp: 2, overflow: "hidden", flexShrink: 0 }; // two lines at most
  return (<>
    {result?.notes?.map((note) => <Quiet key={note} type="warning" title={note} style={line}>{note}</Quiet>)}
    <Quiet title={which} style={line}>
      {result?.group_count > groups && <b>The first {groups} of {result.group_count} · </b>}
      {!days && picked && picked !== one.data_date && <Quiet type="warning" style={{ fontSize: 12 }}>No data for {written(picked)}, the latest before it: </Quiet>}
      {which}
    </Quiet>
  </>);
}

// One card of a page. It asks for its own figures, so a slow card does not hold the others.
function Card({ page, card, date, extra, ...frame }) {
  const [answer, setAnswer] = useState();
  useEffect(() => {
    setAnswer(undefined);
    axios.get(`${API}/${page.id}/cards/${card.id}`, { params: { business_date: date } })
      .then((got) => setAnswer(got.data), (failed) => setAnswer({ state: "error", reason: problem(failed) }));
  }, [page.id, card.id, date, card.kind, JSON.stringify(card.query)]);
  const style = { height: "100%", marginBottom: 0 }, body = { height: "100%", display: "flex", flexDirection: "column" };
  const foot = <Foot from={answer?.made_from} picked={date} result={answer?.result} />;
  if (card.show_as === "figure") {
    return <div {...frame}><Stat title={card.title} extra={extra} style={style} {...figureOf(card, answer)}><Shown card={card} answer={answer} />{foot}</Stat></div>;
  }
  return (
    <div {...frame}>
      <Panel title={card.title} extra={extra} style={style} styles={{ body: { ...body, height: "calc(100% - 56px)", ...(card.show_as === "table" && { padding: "12px 24px" }) } }}>
        <div style={{ flex: 1, minHeight: 0 }}><Shown card={card} answer={answer} /></div>
        {foot}
      </Panel>
    </div>
  );
}

const named = (list) => list.map((one) => ({ value: one.name, label: one.label || one.name }));

// One filter of a card: a column, and its values to keep (a text) or from and to (a number, a date).
function FilterRow({ table, columns, value, onChange, onRemove }) {
  const [offer, setOffer] = useState({ values: [], more: false });
  const type = columns.find((one) => one.name === value.column)?.type;
  useEffect(() => {
    setOffer({ values: [], more: false }); // the values come from the data as this user may see it
    if (type === "text") axios.get(`${API}/values/${encodeURIComponent(table)}`, { params: { column: value.column } }).then((got) => setOffer(got.data), () => {});
  }, [table, value.column, type]);
  const ends = (field, more) => [["low", "From"], ["high", "To"]].map(([end, placeholder]) => field(value[end], (next) => onChange({ ...value, [end]: next }), { key: end, placeholder, ...more }));
  return (
    <div style={{ marginBottom: 8 }}>
      <Space.Compact block>
        <Select style={HALF} allowClear={false} value={value.column} onChange={(column) => onChange({ column })} options={named(columns)} />
        {type === "text" && <Select style={HALF} mode="tags" placeholder="Choose the values" value={value.values || []} onChange={(values) => onChange({ ...value, values })}
                                    options={offer.values.map((one) => ({ value: one, label: String(one) }))} />}
        {type === "number" && ends((now, change, more) => <NumberField style={HALF} value={now} onChange={change} {...more} />)}
        {type === "date" && ends(picker)}
        <Button onClick={onRemove} title="Remove this filter">✕</Button>
      </Space.Compact>
      {offer.more && <Quiet style={{ fontSize: 12 }}>The first {offer.values.length} values are listed. Type a value to use another one.</Quiet>}
    </div>
  );
}

// The popup that adds or changes a card, by choosing: a table, the dates, what to total, how to group, which rows, how to show.
function CardPopup({ page, card, date, tables, onClose, onSaved }) {
  const [pick, setPick] = useState(card ? choicesOf(card) : { table: tables[0]?.name, column: "", figure: "count", group: "", period: "", show_as: "figure", compare: false,
                                                               trend: false, dates: "one", from: "", to: "", filters: [], order: "", first: null });
  const [columns, setColumns] = useState([]);
  const [answer, setAnswer] = useState();
  const ranged = pick.dates === "range", groups = ranged ? [DATED, ...columns] : columns;
  const set = (changes) => setPick((now) => {
    const next = { ...now, ...changes };
    const type = columns.find((one) => one.name === next.column)?.type;
    if (!next.column) next.figure = "count";
    else if (!FIGURES_FOR[type || "text"].includes(next.figure)) next.figure = FIGURES_FOR[type || "text"][0];
    if (next.dates !== "range" && next.group === DATED.name) next.group = "";
    if ([DATED, ...columns].find((one) => one.name === next.group)?.type !== "date") next.period = "";
    if (!next.group) next.show_as = "figure";
    else if (next.show_as === "figure") next.show_as = next.group === DATED.name ? "line" : "bar";
    return next;
  });
  useEffect(() => { if (pick.table) send(axios.get(`${API}/choices/${encodeURIComponent(pick.table)}`)).then((got) => setColumns(got?.columns || [])); }, [pick.table]);

  const cut = pick.first && ORDERED.includes(pick.show_as);
  const only = pick.filters.filter(filterOf), values = only.flatMap((one) => one.values || []);
  const size = { down: `the ${pick.first} largest`, up: `the ${pick.first} smallest`, "": `the first ${pick.first}` }[pick.order];
  const suggested = `${pick.column ? `${FIGURES[pick.figure]} of ${pick.column}` : "Number of rows"}${pick.group ? ` by ${groups.find((one) => one.name === pick.group)?.label || pick.group}` : ""}${cut ? `, ${size}` : ""}${!only.length ? "" : values.length <= 3 && only.every((one) => one.values?.length) ? `, only ${values.join(", ")}` : ", filtered"}`;
  const title = pick.title ?? suggested;
  const made = { title, show_as: pick.show_as, compare: pick.compare, trend: pick.trend, ...asked(pick) };
  useEffect(() => {
    if (!pick.table) return undefined;
    setAnswer(undefined);
    const wait = setTimeout(() => axios.post(`${API}/preview`, { ...made, business_date: date })
      .then((got) => setAnswer(got.data), (failed) => setAnswer({ state: "error", reason: problem(failed) })), 300);
    return () => clearTimeout(wait);
  }, [JSON.stringify(made.query), made.kind]);

  const save = () => send(card
    ? axios.put(`${API}/${page.id}/cards/${card.id}`, made)
    : axios.post(`${API}/${page.id}/cards`, { ...made, size: { figure: "sm", table: "xl" }[pick.show_as] || "md" }), card ? "Card saved." : "Card added.")
    .then((ok) => ok && onSaved());
  const type = columns.find((one) => one.name === pick.column)?.type || "text";
  const foot = <Foot from={answer?.made_from} picked={date} result={answer?.result} />;
  return (
    <Popup title={card ? "Change card" : "Add card"} open width={980} onClose={onClose}>
      <div style={{ display: "grid", gridTemplateColumns: "400px 1fr", gap: 32 }}>
        <Form layout="vertical">
          <Form.Item label="1. Table">
            <Select allowClear={false} value={pick.table} onChange={(table) => set({ table, column: "", group: "", filters: [] })} options={tables.map((one) => ({ value: one.name, label: one.title }))} />
          </Form.Item>
          <Form.Item label="2. Which dates of data">
            <Select allowClear={false} showSearch={false} value={pick.dates} onChange={(dates) => set({ dates })}
                    options={[{ value: "one", label: "One date: the date picked on the page" }, { value: "range", label: "From a date to a date" }]} />
            {ranged && (
              <FromTo block style={{ marginTop: 8 }} from={pick.from} to={pick.to} onChange={set} first="From the first data" last="Up to the date on the page" />
            )}
          </Form.Item>
          <Form.Item label="3. What to total">
            <Space.Compact block>
              <Select style={HALF} allowClear={false} value={pick.column} onChange={(column) => set({ column })} options={[{ value: "", label: "The rows" }, ...named(columns)]} />
              <Select style={HALF} allowClear={false} value={pick.figure} disabled={!pick.column} onChange={(figure) => set({ figure })}
                      options={choices(FIGURES).filter((one) => FIGURES_FOR[type].includes(one.value))} />
            </Space.Compact>
          </Form.Item>
          <Form.Item label="4. How to group it">
            <Space.Compact block>
              <Select style={HALF} allowClear={false} value={pick.group} onChange={(group) => set({ group })} options={[{ value: "", label: "No grouping: one figure" }, ...named(groups)]} />
              {groups.find((one) => one.name === pick.group)?.type === "date"
                && <Select style={HALF} allowClear={false} value={pick.period} onChange={(period) => set({ period })} options={choices(PERIODS)} />}
            </Space.Compact>
          </Form.Item>
          <Form.Item label="5. Only these rows" extra={pick.filters.length > 1 ? "A row must fit every filter." : undefined}>
            {pick.filters.map((one, at) => (
              <FilterRow key={at} table={pick.table} columns={columns} value={one} onChange={(next) => set({ filters: pick.filters.map((old, place) => (place === at ? next : old)) })}
                         onRemove={() => set({ filters: pick.filters.filter((_, place) => place !== at) })} />
            ))}
            <Button size="small" disabled={!columns.length} onClick={() => set({ filters: [...pick.filters, { column: columns[0].name }] })}>Add a filter</Button>
          </Form.Item>
          <Form.Item label="6. How to show it">
            <Select allowClear={false} value={pick.show_as} onChange={(show_as) => set({ show_as })}
                    options={choices(KINDS).filter((one) => (one.value === "figure") === !pick.group)} />
            {pick.show_as === "figure" && !ranged && (
              <Space orientation="vertical" style={{ marginTop: 12 }}>
                <span><Switch size="small" checked={pick.compare} onChange={(compare) => set({ compare })} /> Show the change against the previous date</span>
                <span><Switch size="small" checked={pick.trend} onChange={(trend) => set({ trend })} /> Show a small trend line</span>
              </Space>
            )}
            {ORDERED.includes(pick.show_as) && (
              <Space orientation="vertical" style={{ marginTop: 12, width: "100%" }}>
                <Select allowClear={false} showSearch={false} style={{ width: "100%" }} value={pick.order} onChange={(order) => set({ order })} options={choices(ORDERS)} />
                <Space>
                  <Checkbox checked={pick.first != null} onChange={(event) => set({ first: event.target.checked ? 10 : null })}>Show only the first</Checkbox>
                  <NumberField style={{ width: 90 }} min={1} precision={0} disabled={pick.first == null} value={pick.first ?? 10} onChange={(first) => set({ first: first || 1 })} />
                </Space>
              </Space>
            )}
          </Form.Item>
          <Form.Item label="7. Title"><TextField value={title} onChange={(event) => set({ title: event.target.value || undefined })} /></Form.Item>
          <Button type="primary" block disabled={!pick.table || !title} onClick={save}>{card ? "Save" : "Add card"}</Button>
        </Form>
        <div>
          <Quiet style={{ display: "block", marginBottom: 8 }}>How it will look</Quiet>
          <div style={{ height: 340 }}>
            {pick.show_as === "figure"
              ? <Stat title={title} {...figureOf(made, answer)}><Shown card={made} answer={answer} />{foot}</Stat>
              : <Panel title={title} style={{ height: "100%", marginBottom: 0 }} styles={{ body: { height: "calc(100% - 56px)", display: "flex", flexDirection: "column" } }}>
                  <div style={{ flex: 1, minHeight: 0 }}><Shown card={made} answer={answer} /></div>{foot}
                </Panel>}
          </div>
        </div>
      </div>
    </Popup>
  );
}

// A small popup that asks for one name.
const Naming = ({ title, value, button, onSave, onClose }) => (
  <Popup title={title} open onClose={onClose}>
    <Form layout="vertical" initialValues={{ name: value }} onFinish={({ name }) => onSave(name)}>
      <Form.Item name="name" label="Name" rules={required}><TextField autoFocus /></Form.Item>
      <Button type="primary" htmlType="submit" block>{button}</Button>
    </Form>
  </Popup>
);

// The Dashboards screen: the user's pages of figures and charts. Ready-made, do not rebuild.
export default function Dashboards() {
  const [pages, setPages] = useState();
  const [pageId, setPageId] = useState(null);
  const [date, setDate] = useState(null); // the business date picked at the top; empty: the newest data
  const [arranging, setArranging] = useState(false);
  const [open, setOpen] = useState(null); // the popup that is open: { what, card }
  const [offer, setOffer] = useState({ tables: [], roles: [] });
  const [dragged, setDragged] = useState(null);
  const [narrow, setNarrow] = useState(window.innerWidth < 900);
  const load = (pick) => axios.get(API).then((answer) => {
    setPages(answer.data.pages);
    setPageId((now) => pick || (answer.data.pages.some((one) => one.id === now) ? now : answer.data.pages[0]?.id ?? null));
  });
  useEffect(() => {
    load();
    axios.get(`${API}/choices`).then((answer) => setOffer(answer.data));
    const resized = () => setNarrow(window.innerWidth < 900);
    window.addEventListener("resize", resized);
    return () => window.removeEventListener("resize", resized);
  }, []);
  if (!pages) return <Loading />;

  const page = pages.find((one) => one.id === pageId);
  const cards = page ? inOrder(page.cards) : [], spots = placed(cards);
  const address = `${API}/${pageId}`;
  const done = (pick) => { setOpen(null); return load(pick); };
  const change = (body, said) => send(axios.put(address, body), said).then((ok) => ok && done());
  // Saves the cards in this order: every card's place and size, in one go.
  const arrange = (ordered) => send(axios.put(`${address}/layout`, { positions: placed(ordered) })).then(() => load());
  const drop = (onto) => {
    if (dragged && dragged !== onto.id) {
      const rest = cards.filter((one) => one.id !== dragged);
      rest.splice(rest.indexOf(onto), 0, cards.find((one) => one.id === dragged));
      arrange(rest);
    }
    setDragged(null);
  };
  const resize = (card, size) => send(axios.put(`${address}/cards/${card.id}`, { size })).then((ok) => ok && arrange(cards.map((one) => (one.id === card.id ? { ...one, size } : one))));

  const pageMenu = [
    { key: "new", label: "New page", onClick: () => setOpen({ what: "new" }) },
    ...(page?.can_edit ? [
      { key: "rename", label: "Rename", onClick: () => setOpen({ what: "rename" }) },
      { key: "first", label: page.is_default ? "No longer my first page" : "Make it my first page", onClick: () => change({ is_default: !page.is_default }, "Saved.") },
      { key: "share", label: "Share", onClick: () => setOpen({ what: "share" }) },
      { key: "remove", label: "Remove", danger: true,
        onClick: () => confirm(`Remove the page ${page.title}?`, () => send(axios.delete(address), "Page removed.").then(() => done()), "Its cards go with it.") },
    ] : []),
  ];
  const cardMenu = (card) => [
    { key: "rename", label: "Rename", onClick: () => setOpen({ what: "name card", card }) },
    { key: "change", label: "Change", onClick: () => setOpen({ what: "card", card }) },
    { key: "remove", label: "Remove", danger: true, onClick: () => confirm(`Remove the card ${card.title}?`, () => send(axios.delete(`${address}/cards/${card.id}`), "Card removed.").then(() => load())) },
  ];
  const tabs = pages.map((one) => ({ key: String(one.id), label: <>{one.title}{!one.can_edit && <Quiet style={{ marginLeft: 8, fontSize: 12 }}>from {one.owner}</Quiet>}</> }));

  return (
    <>
      <PageTitle title="Dashboards" note="Your own pages of figures and charts. Every card is worked out again when the page opens.">
        <DatePicker placeholder="Newest data" value={date ? dayjs(date) : null} onChange={(picked) => setDate(picked ? picked.format("YYYY-MM-DD") : null)} />
        {page?.can_edit && <Button onClick={() => setArranging(!arranging)}>{arranging ? "Done" : "Arrange"}</Button>}
        {page?.can_edit && <Button type="primary" disabled={!offer.tables.length} onClick={() => setOpen({ what: "card" })}>Add card</Button>}
        <Menu items={pageMenu} />
      </PageTitle>
      {pages.length > 0 && <Tabs activeKey={String(pageId)} onChange={(key) => { setPageId(Number(key)); setArranging(false); }} items={tabs} />}
      {page && !page.can_edit && <Note text={`${page.owner} shared this page with you. You can look at it, with the data you may see. Only ${page.owner} can change it.`} />}
      {arranging && <Note text="Drag a card onto another one to move it there, and pick its size. Press Done when the page looks right." />}
      {!page && <Panel><Empty text="No page yet. Make your first page, then add cards to it." /><div style={{ textAlign: "center" }}><Button type="primary" onClick={() => setOpen({ what: "new" })}>New page</Button></div></Panel>}
      {page && cards.length === 0 && <Panel><Empty text={page.can_edit ? "This page has no card yet. Press Add card." : "This page has no card yet."} /></Panel>}
      <div style={{ display: "grid", gridTemplateColumns: narrow ? "1fr" : "repeat(12, 1fr)", gridAutoRows: ROW, gap: GAP }}>
        {page && cards.map((card) => {
          const { x, y, w, h } = spots[card.id];
          const moving = arranging && { draggable: true, onDragStart: () => setDragged(card.id), onDragOver: (event) => event.preventDefault(), onDrop: () => drop(card) };
          return (
            <Card key={card.id} page={page} card={card} date={date} {...moving}
                  style={{ gridColumn: narrow ? "auto" : `${x + 1} / span ${w}`, gridRow: narrow ? `span ${h}` : `${y + 1} / span ${h}`, minWidth: 0,
                           cursor: arranging ? "move" : undefined, opacity: dragged === card.id ? 0.4 : 1 }}
                  extra={arranging
                    ? <Select size="small" allowClear={false} showSearch={false} style={{ minWidth: 110 }} value={card.size} onChange={(size) => resize(card, size)}
                              options={Object.entries(SIZES).map(([value, [label]]) => ({ value, label }))} />
                    : page.can_edit && <Menu items={cardMenu(card)} />} />
          );
        })}
      </div>

      {open?.what === "card" && <CardPopup page={page} card={open.card} date={date} tables={offer.tables} onClose={() => setOpen(null)} onSaved={() => done()} />}
      {open?.what === "new" && <Naming title="New page" button="Make the page" onClose={() => setOpen(null)}
                                       onSave={(title) => send(axios.post(API, { title }), "Page made.").then((made) => made && done(made.id))} />}
      {open?.what === "rename" && <Naming title="Rename the page" value={page.title} button="Save" onClose={() => setOpen(null)} onSave={(title) => change({ title }, "Saved.")} />}
      {open?.what === "name card" && <Naming title="Rename the card" value={open.card.title} button="Save" onClose={() => setOpen(null)}
                                             onSave={(title) => send(axios.put(`${address}/cards/${open.card.id}`, { title }), "Saved.").then((ok) => ok && done())} />}
      {open?.what === "share" && (
        <Popup title={`Share ${page.title}`} open onClose={() => setOpen(null)}>
          <Form layout="vertical" initialValues={{ roles: page.shared_with }} onFinish={({ roles }) => change({ shared_with: roles }, roles.length ? "Page shared." : "The page is yours alone again.")}>
            <Form.Item name="roles" label="Roles that may look at this page" extra="They cannot change it, and each person sees only the data that person may see.">
              <Select mode="multiple" options={offer.roles.map((one) => ({ value: one, label: one }))} />
            </Form.Item>
            <Button type="primary" htmlType="submit" block>Save</Button>
          </Form>
        </Popup>
      )}
    </>
  );
}
