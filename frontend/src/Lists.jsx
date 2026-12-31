import React, { useEffect, useState } from "react";
import { Form, Space, Switch } from "antd";
import axios from "axios";
import { Button, NumberField, PageTitle, Panel, Popup, Quiet, Select, Table, TextField, error, problem, success } from "./parts.jsx";

const required = [{ required: true, message: "Please fill this in." }];

// The Lists screen: the app's lists of allowed values. Ready-made, do not rebuild.
export default function Lists() {
  const [lists, setLists] = useState([]);
  const [name, setName] = useState(null);
  const [values, setValues] = useState(null);
  const [editing, setEditing] = useState(null); // null: closed, {}: a new value, a value: change it
  const address = `/api/lists/${encodeURIComponent(name)}`;
  const load = () => name && axios.get(address).then((answer) => setValues(answer.data.values));
  useEffect(() => { axios.get("/api/lists").then((answer) => { setLists(answer.data.lists); setName(answer.data.lists[0] || null); }); }, []);
  useEffect(() => { load(); }, [name]);

  const send = (request, done) => request.then(() => { success(done); setEditing(null); }, (failed) => error(problem(failed))).then(load);
  const change = (one, body, done) => send(axios.put(`${address}/${encodeURIComponent(one.code)}`, body), done);
  const save = ({ code, label, order }) => (editing.code
    ? change(editing, { label, order }, "Value saved.")
    : send(axios.post(address, { code, label, order: order ?? null }), "Value added."));

  const columns = [
    { title: "Code", dataIndex: "code", width: 220 },
    { title: "Label", dataIndex: "label" },
    { title: "Order", dataIndex: "order", width: 100 },
    { title: "On", dataIndex: "active", width: 100,
      render: (active, one) => <Switch checked={active} onChange={(on) => change(one, { active: on }, on ? "Switched on." : "Switched off.")} /> },
    { title: "", align: "right", render: (_, one) => <Button type="link" onClick={() => setEditing(one)}>Change</Button> },
  ];
  return (
    <>
      <PageTitle title="Lists" note="The allowed values of each list. A value is never deleted: switch it off, and on again when needed.">
        <Button type="primary" disabled={!name} onClick={() => setEditing({})}>Add value</Button>
      </PageTitle>
      <Panel flush>
        <Space wrap style={{ padding: "16px 20px" }}>
          <Select allowClear={false} value={name} onChange={setName} options={lists.map((one) => ({ value: one, label: one }))} />
          {values && <Quiet>{values.filter((one) => one.active).length} on, {values.filter((one) => !one.active).length} off</Quiet>}
        </Space>
        <Table rows={values} rowKey="code" columns={columns} empty="No value in this list yet." />
      </Panel>
      <Popup title={editing?.code ? `Change ${editing.code}` : "Add value"} open={!!editing} onClose={() => setEditing(null)}>
        <Form layout="vertical" onFinish={save} initialValues={editing || {}}>
          {!editing?.code && <Form.Item name="code" label="Code" extra="What is stored in the data. It cannot be changed later." rules={required}><TextField autoFocus /></Form.Item>}
          <Form.Item name="label" label="Label" rules={required}><TextField /></Form.Item>
          <Form.Item name="order" label="Order" extra={editing?.code ? null : "Leave empty to put it at the end."}><NumberField /></Form.Item>
          <Button type="primary" htmlType="submit" block>{editing?.code ? "Save" : "Add value"}</Button>
        </Form>
      </Popup>
    </>
  );
}
