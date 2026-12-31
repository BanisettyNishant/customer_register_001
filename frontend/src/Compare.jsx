import React, { useEffect, useState } from "react";
import { Space } from "antd";
import axios from "axios";
import { SHOW } from "./AccountRows.jsx";
import { Back, downloadState, monthName } from "./Accounts.jsx";
import { DownloadBehind, Empty, Loading, PageTitle, Panel, Quiet, Select, Stat, Table, Tabs, Tiles, error, number, problem } from "./parts.jsx";

const KEY = "Account number";
const text = (kind) => (value) => (SHOW[kind] || ((one) => one ?? "–"))(value);

// Two versions side by side: accounts added, removed, and changed with the old and the new value.
// The address holds the two versions: <month>/<version> of before, then of after. "-" is not chosen yet.
export default function Compare({ path, onOpen }) {
  const chosen = [path.slice(0, 2), path.slice(2, 4)].map((one) => (one.length === 2 && one[0] !== "-" ? one.join("/") : undefined));
  const [before, after] = chosen;
  const [versions, setVersions] = useState([]);
  const [found, setFound] = useState(null); // null: nothing to show, "asking": being worked out
  const [tab, setTab] = useState("changed");
  const at = before && after && `/api/accounts/compare/${before}/${after}`;
  useEffect(() => { axios.get("/api/accounts/versions").then((answer) => setVersions(answer.data.versions), (failed) => error(problem(failed))); }, []);
  useEffect(() => {
    let old = false;
    setFound(at ? "asking" : null);
    if (at) {
      axios.get(at).then((answer) => { if (!old) setFound(answer.data); }, (failed) => { if (!old) { setFound(null); error(problem(failed)); } });
    }
    return () => { old = true; };
  }, [at]);
  const choose = (place) => (value) => {
    const next = chosen.map((one, index) => (index === place ? value : one) || "-/-");
    onOpen(`accounts/compare/${next.join("/")}`);
  };
  const options = (other) => versions.map((one) => ({ value: `${one.month}/${one.version}`, label: `${monthName(one.month)}, version ${one.version} (${number(one.rows)} rows)` }))
    .filter((one) => one.value !== other);
  const kinds = Object.fromEntries((found?.columns || []).map((one) => [one.name, one.kind]));
  const whole = (found?.columns || []).map(({ name, kind }) => ({ title: name, dataIndex: name, align: kind === "decimal" ? "right" : undefined, render: text(kind) }));
  const lines = (show) => (_, one) => one.columns.map((name) => <div key={name}>{show(name, one)}</div>);
  const changed = [
    { title: KEY, render: (_, one) => one.new[KEY] },
    ...(kinds["Customer name"] ? [{ title: "Customer name", render: (_, one) => one.new["Customer name"] ?? "–" }] : []),
    { title: "What changed", render: lines((name) => name) },
    { title: "Before", render: lines((name, one) => <Quiet>{text(kinds[name])(one.old[name])}</Quiet>) },
    { title: "After", render: lines((name, one) => <>{text(kinds[name])(one.new[name])}{name === "Mobile" && one.old[name] === one.new[name] && <Quiet> (other digits changed)</Quiet>}</>) },
  ];
  const counts = found?.counts;
  return (
    <>
      <PageTitle title={<><Back onClick={() => onOpen("accounts")} /> Compare two versions</>} note="Of the same month or of two months. Deleted versions are left out.">
        {counts && <DownloadBehind text="Download to Excel" make={() => axios.post(`${at}/download`)} state={downloadState} />}
      </PageTitle>
      <Panel>
        <Space wrap size="large">
          <label><Quiet style={{ display: "block", marginBottom: 4 }}>Before</Quiet>
            <Select placeholder="Choose a version" style={{ width: 340 }} value={versions.length ? before : undefined} options={options(after)} onChange={choose(0)} /></label>
          <label><Quiet style={{ display: "block", marginBottom: 4 }}>After</Quiet>
            <Select placeholder="Choose a version" style={{ width: 340 }} value={versions.length ? after : undefined} options={options(before)} onChange={choose(1)} /></label>
        </Space>
      </Panel>
      {found === "asking" && <Loading />}
      {!found && <Empty text="Choose the two versions to compare." />}
      {counts && (
        <>
          <Tiles>
            <Stat title="Added" value={number(counts.added)} />
            <Stat title="Removed" value={number(counts.removed)} />
            <Stat title="Changed" value={number(counts.changed)} />
            <Stat title="Same in both" value={number(counts.unchanged)} />
          </Tiles>
          <Tabs activeKey={tab} onChange={setTab} items={[["changed", "Changed"], ["added", "Added"], ["removed", "Removed"]].map(([key, label]) => ({ key, label: `${label} (${number(counts[key])})` }))} />
          <Panel flush>
            {tab === "changed"
              ? <Table key={tab} rowKey={(one) => one.new[KEY]} rows={found.changed} total={counts.changed} columns={changed} empty="No account changed." />
              : <Table key={tab} rowKey={KEY} rows={found[tab]} total={counts[tab]} columns={whole} empty={`No account was ${tab}.`} scroll={{ x: "max-content" }} />}
            {counts[tab] > found[tab].length && <Quiet style={{ display: "block", padding: "0 20px 12px" }}>The download to Excel holds up to 3,00,000.</Quiet>}
          </Panel>
        </>
      )}
    </>
  );
}
