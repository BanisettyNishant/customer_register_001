import React, { useEffect, useState } from "react";
import { Space } from "antd";
import axios from "axios";
import dayjs from "dayjs";
import { Avatar, DatePicker, PageTitle, Panel, Quiet, Select, Table, Tag, TextField } from "./parts.jsx";

// The colour of an action: red for something refused or taken away, green for something added, blue for the rest.
const colour = (action) => (/failed|locked|remove|disable|reject/.test(action) ? "red" : /add|grant|assign|enable|load|append|restore/.test(action) ? "green" : "blue");

// The Audit screen: who did what and when, in the viewer's own time. Read only. Ready-made, do not rebuild.
export default function Audit() {
  const [filters, setFilters] = useState({});
  const [data, setData] = useState({});
  useEffect(() => {
    const params = Object.fromEntries(Object.entries(filters).filter(([, value]) => value));
    axios.get("/api/audit", { params }).then((answer) => setData(answer.data));
  }, [filters]);
  const set = (name) => (value) => setFilters({ ...filters, [name]: value });
  const day = (name) => (value) => set(name)(value ? value.format("YYYY-MM-DD") : null);

  const columns = [
    { title: "When", dataIndex: "when", width: 200, render: (when) => <>{dayjs(when).format("DD MMM YYYY")} <Quiet>{dayjs(when).format("HH:mm:ss")}</Quiet></> },
    { title: "Who", dataIndex: "who", render: (who) => (who ? <Space><Avatar name={who} size={24} />{who}</Space> : <Quiet>system</Quiet>) },
    { title: "Action", dataIndex: "action", render: (action) => <Tag color={colour(action)}>{action.replaceAll("_", " ")}</Tag> },
    { title: "On", render: (_, one) => [one.item_type, one.item_id].filter(Boolean).join(" ") },
    { title: "Details", dataIndex: "details", render: (details, one) => details &&
        <Quiet>{Object.entries(details).filter(([, value]) => value !== null && value !== one.action).map(([key, value]) => `${key.replaceAll("_", " ")}: ${[].concat(value).join(", ")}`).join(" · ")}</Quiet> },
  ];
  return (
    <>
      <PageTitle title="Audit" note="Every change, download and login, newest first. Up to 200 are shown: narrow with the filters." />
      <Panel flush>
        <Space wrap style={{ padding: "16px 20px" }}>
          <Select placeholder="Any user" options={(data.users || []).map((name) => ({ value: name, label: name }))} onChange={set("who")} />
          <TextField placeholder="Action, for example login" style={{ width: 220 }}
                     onChange={(event) => set("action")(event.target.value.trim().replaceAll(" ", "_"))} />
          <DatePicker placeholder="From" onChange={day("date_from")} />
          <DatePicker placeholder="To" onChange={day("date_to")} />
        </Space>
        <Table rows={data.records} columns={columns} empty="No record fits these filters." />
      </Panel>
    </>
  );
}
