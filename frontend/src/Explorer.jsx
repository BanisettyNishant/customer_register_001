import React, { useEffect, useRef, useState } from "react";
import { Tree } from "antd";
import axios from "axios";
import Editor, { loader } from "@monaco-editor/react";
import * as monaco from "monaco-editor/editor/editor.api.js";
import "monaco-editor/features/register.all.js";
import "monaco-editor/languages/definitions/sql/register.js";
import EditorWorker from "monaco-editor/editor/editor.worker.js?worker";
import { BRAND } from "./brand.js";
import { Button, Download, Empty, FromTo, Loading, Note, PageTitle, Panel, Quiet, Select, Table, day, number, problem } from "./parts.jsx";

// The editor is carried inside the app: nothing is fetched from another site, so it works on a closed network.
self.MonacoEnvironment = { getWorker: () => new EditorWorker() };
loader.config({ monaco });

const API = "/api/explorer";
const WORDS = ["SELECT", "FROM", "WHERE", "GROUP BY", "ORDER BY", "HAVING", "LIMIT", "JOIN", "LEFT JOIN", "ON", "USING", "AS", "AND", "OR",
               "NOT", "IN", "IS NULL", "IS NOT NULL", "LIKE", "BETWEEN", "CASE", "WHEN", "THEN", "ELSE", "END", "DISTINCT", "UNION ALL",
               "WITH", "COUNT", "SUM", "AVG", "MIN", "MAX", "ASC", "DESC"];
const NUMBERS = /INT|DECIMAL|DOUBLE|FLOAT/;
const MONO = { fontFamily: "Consolas, 'Courier New', monospace", fontSize: 13 };

// Autofill: after "table." or "alias." only the columns of that table; elsewhere the tables first, then every column, then the SQL words.
const autofill = (tables) => ({
  triggerCharacters: ["."],
  provideCompletionItems(model, position) {
    const word = model.getWordUntilPosition(position);
    const range = new monaco.Range(position.lineNumber, word.startColumn, position.lineNumber, word.endColumn);
    const Kind = monaco.languages.CompletionItemKind;
    const item = (label, kind, detail) => ({ label, insertText: label, kind, detail, range, sortText: `${[Kind.Struct, Kind.Field, Kind.Keyword].indexOf(kind)}${label}` });
    const columns = (table) => table.columns.map((column) => item(column.name, Kind.Field, `${table.name} · ${column.type}`));
    const named = (name) => tables.find((table) => table.name.toLowerCase() === name?.toLowerCase());
    const owner = model.getLineContent(position.lineNumber).slice(0, word.startColumn - 1).match(/([A-Za-z_]\w*)\.$/)?.[1];
    if (owner) { // a table, or the short name a table was given in this query: "FROM sales s"
      const short = [...model.getValue().matchAll(new RegExp(`\\b([A-Za-z_]\\w*)\\s+(?:AS\\s+)?${owner}\\b`, "gi"))].map((found) => named(found[1]));
      const table = named(owner) || short.find(Boolean);
      return { suggestions: table ? columns(table) : [] };
    }
    const all = new Map(tables.flatMap(columns).map((one) => [one.label, one])); // a column of two tables is offered once
    return { suggestions: [...tables.map((table) => item(table.name, Kind.Struct, table.table)), ...all.values(), ...WORDS.map((one) => item(one, Kind.Keyword))] };
  },
});

// A figure gets separators, as on the dashboards. A column of numbers is a figure when it has decimals, or when the query made it
// as a sum or a count. Any other whole number can be an id, a code or a year and stays as it is, and so does a number of more than 15 digits.
const isFigure = (name, type, { sql, rows }) => NUMBERS.test(type) && (type === "HUGEINT" || /^(sum|count)(_star)?\(/i.test(name)
  || new RegExp(`\\b(sum|count)\\s*\\([^()]*\\)\\s*(as\\s+)?"?${name.replace(/\W/g, "\\$&")}(?!\\w)`, "i").test(sql)
  || rows.some((row) => String(row[name]).includes(".")));
const cell = (value, figure) => {
  if (value === null) return <Quiet italic>null</Quiet>;
  const text = typeof value === "object" ? JSON.stringify(value) : String(value);
  const [, decimals = ""] = text.split(".");
  return figure && /^-?\d+(\.\d+)?$/.test(text) && text.replace(/\D/g, "").length <= 15 ? number(text, decimals.length) : text;
};

const DATES = { newest: "Newest date", range: "Range", all: "All dates" };
// What a table is made from, short: its date, or its first and last date and how many there are.
const datesOf = ({ data_date, dates }) => (dates
  ? `${day(dates[0].data_date)}${dates.length > 1 ? ` to ${day(dates.at(-1).data_date)}` : ""}, ${dates.length} ${dates.length > 1 ? "dates" : "date"}` : day(data_date));
const versionsOf = (one, key, words) => {
  const all = (one.dates || [one]).map((each) => each[key]).filter(Boolean), low = Math.min(...all), high = Math.max(...all);
  return !all.length ? "" : low === high ? `, ${words} version ${low}` : `, ${words} versions ${low} to ${high}`;
};

// The Data explorer screen: write a query over the app's tables and see the rows. Ready-made, do not rebuild.
export default function Explorer() {
  const [tables, setTables] = useState();
  const [result, setResult] = useState(null); // the rows loaded so far of the query that ran last
  const [wrong, setWrong] = useState(null);
  const [busy, setBusy] = useState(false);
  const [pick, setPick] = useState({ dates: "newest", from: "", to: "" });
  const [reading, setReading] = useState(false); // the list for other dates is on its way
  const editor = useRef(), loading = useRef(false), run = useRef();
  const which = { dated: pick.dates !== "newest", ...(pick.dates === "range" && { first: pick.from || undefined, last: pick.to || undefined }) };
  useEffect(() => {
    let old = false; // the user has picked other dates since
    setReading(true);
    axios.get(API, { params: which }).then((answer) => old || setTables(answer.data.tables), (failed) => { if (!old) { setTables([]); setWrong(problem(failed)); } })
      .finally(() => old || setReading(false));
    return () => { old = true; };
  }, [JSON.stringify(which)]);
  useEffect(() => {
    const filled = monaco.languages.registerCompletionItemProvider("sql", autofill((tables || []).filter((one) => !one.message)));
    return () => filled.dispose();
  }, [tables]);

  // `asked`: the query and its dates. The next rows are asked with the same ones, whatever stands on the screen by then.
  const ask = (asked, offset) => axios.post(`${API}/run`, { ...asked, offset })
    .then((answer) => ({ ...answer.data, asked, sql: asked.sql, rows: answer.data.rows.map((row, at) => ({ ...row, wekalp_row: offset + at })) }));
  run.current = () => {
    setBusy(true);
    setWrong(null);
    ask({ sql: editor.current.getValue(), ...which }, 0).then(setResult, (failed) => { setResult(null); setWrong(problem(failed)); }).finally(() => setBusy(false));
  };
  // The next rows, when the user has scrolled to the end of the ones on the screen.
  const more = (event) => {
    const box = event.currentTarget;
    if (!result?.more || loading.current || box.scrollHeight - box.scrollTop - box.clientHeight > 200) return;
    loading.current = true;
    ask(result.asked, result.rows.length)
      .then((next) => setResult((now) => (now?.asked === next.asked ? { ...now, rows: [...now.rows, ...next.rows], more: next.more } : now)),
            (failed) => setWrong(problem(failed)))
      .finally(() => { loading.current = false; });
  };
  const put = (text) => { // a name from the list goes into the query where the cursor stands
    editor.current.executeEdits("list", [{ range: editor.current.getSelection(), text, forceMoveMarkers: true }]);
    editor.current.focus();
  };
  const mounted = (made) => {
    editor.current = made;
    made.addCommand(monaco.KeyMod.CtrlCmd | monaco.KeyCode.Enter, () => run.current());
  };

  if (!tables) return <Loading />;
  const line = (name, note) => <span style={MONO}>{name} <Quiet style={{ fontSize: 12, fontFamily: "Roboto, sans-serif" }}>{note}</Quiet></span>;
  const tree = tables.map((table) => ({
    key: table.name, name: table.name,
    title: <>{line(table.name, table.table)}{(table.data_date || table.dates) && <Quiet style={{ display: "block", fontSize: 12 }}>{datesOf(table)}</Quiet>}
      {table.message && <Quiet type="warning" style={{ display: "block", fontSize: 12 }}>{table.message}</Quiet>}</>,
    children: table.columns.map((column) => ({ key: `${table.name}.${column.name}`, name: column.name, title: line(column.name, column.type.toLowerCase()), isLeaf: true })),
  }));
  const figures = new Set((result?.columns || []).filter((name, at) => isFigure(name, result.types[at], result)));
  const columns = (result?.columns || []).map((name, at) => ({
    key: name, width: 160, ellipsis: true, align: NUMBERS.test(result.types[at]) ? "right" : "left",
    title: <>{name} <Quiet style={{ fontSize: 11, fontWeight: 400 }}>{result.types[at].toLowerCase()}</Quiet></>, render: (_, row) => cell(row[name], figures.has(name)),
  }));
  const used = (result?.made_from || []).filter((one) => new RegExp(`\\b${one.name}\\b`, "i").test(result.sql));
  const notes = Object.entries(result?.notes || {}).flatMap(([name, said]) => said.map((one) => `${name}: ${one}`));
  return (
    <>
      <PageTitle title="Data explorer" note="Write a query over the tables on the left and see the rows. A query can only read." />
      <div style={{ display: "flex", flexWrap: "wrap", gap: 24, alignItems: "flex-start" }}>
        <Panel title="Tables" loading={reading} style={{ flex: "1 0 260px", maxWidth: 340, marginBottom: 0 }} styles={{ body: { padding: "8px 8px 12px", maxHeight: 640, overflowY: "auto" } }}>
          {tables.length ? <Tree blockNode selectedKeys={[]} defaultExpandedKeys={[tables[0].name]} treeData={tree} onSelect={(_, { node }) => put(node.name)} />
                         : <Empty text="No table is open to you here." />}
          {tables.length > 0 && <Quiet style={{ display: "block", fontSize: 12, padding: "8px 8px 0" }}>Click a name to put it into the query.</Quiet>}
        </Panel>
        <div style={{ flex: "1 1 520px", minWidth: 0 }}>
          <Panel flush>
            <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: 12, padding: "12px 20px", borderBottom: `1px solid ${BRAND.line}` }}>
              <Quiet>Dates of data</Quiet>
              <Select allowClear={false} showSearch={false} style={{ width: 150 }} value={pick.dates} onChange={(dates) => setPick({ ...pick, dates })}
                      options={Object.entries(DATES).map(([value, label]) => ({ value, label }))} />
              {pick.dates === "range" && <FromTo style={{ flex: "1 1 300px", maxWidth: 380 }} from={pick.from} to={pick.to} onChange={(end) => setPick({ ...pick, ...end })}
                                                 first="From the first data" last="To the newest data" />}
              {which.dated && <Quiet style={{ fontSize: 12 }}>The column wekalp_date holds the date of each row.</Quiet>}
            </div>
            <Editor height={220} language="sql" onMount={mounted}
                    options={{ minimap: { enabled: false }, fontSize: 14, scrollBeyondLastLine: false, automaticLayout: true, wordWrap: "on", wordBasedSuggestions: "off",
                               padding: { top: 12 }, placeholder: "SELECT ... FROM ...   Ctrl+Space offers the names." }} />
            <div style={{ display: "flex", alignItems: "center", gap: 12, padding: "12px 20px", borderTop: `1px solid ${BRAND.line}` }}>
              <Button type="primary" loading={busy} onClick={() => run.current()}>Run</Button>
              <Quiet style={{ flex: 1 }}>or press Ctrl+Enter</Quiet>
              <Download make={() => axios.post(`${API}/download`, { sql: editor.current.getValue(), ...which })} />
            </div>
          </Panel>
          {wrong && <Note type="error" text={wrong} />}
          {result && (
            <Panel flush style={{ marginBottom: 0 }}>
              <Table rows={result.rows} rowKey="wekalp_row" columns={columns} size="small" pagination={false} virtual
                     scroll={{ x: columns.length * 160, y: 400 }} onScroll={more} empty="The query gives no rows." />
              {notes.length > 0 && <div style={{ padding: "10px 20px", maxHeight: 90, overflowY: "auto" }}>{notes.map((one) => <Quiet key={one} type="warning" style={{ display: "block", fontSize: 12 }}>{one}</Quiet>)}</div>}
              <Quiet style={{ display: "block", padding: "10px 20px", fontSize: 12, borderTop: `1px solid ${BRAND.line}` }}>
                {number(result.rows.length)} rows loaded{result.more ? ". Scroll down for more." : ", that is all."}
                {used.length > 0 && ` Made from: ${used.map((one) => `${one.table} of ${datesOf(one)}${versionsOf(one, "data_version", "data")}${versionsOf(one, "definition_version", "definition")}`).join("; ")}.`}
              </Quiet>
            </Panel>
          )}
        </div>
      </div>
    </>
  );
}
