import React, { useEffect, useState } from "react";
import { Form, Space, Switch, Typography } from "antd";
import axios from "axios";
import { Avatar, Button, Note, PageTitle, Panel, Popup, Quiet, Select, Table, Tag, TextField, error, problem, success } from "./parts.jsx";

// The Users screen: users, their roles, and which screens a role may open, which actions it may do and which data it may see. Ready-made, do not rebuild.
export default function Users() {
  const [data, setData] = useState(null);
  const [adding, setAdding] = useState(false);
  const [shown, setShown] = useState(null); // a temporary password to show once
  const [role, setRole] = useState("");
  const [granting, setGranting] = useState(false);
  const [grantForm] = Form.useForm();
  const grantTable = Form.useWatch("table", grantForm);
  const load = () => axios.get("/api/users").then((answer) => setData(answer.data));
  useEffect(() => { load(); }, []);

  // Sends a change, says how it went, and reads the lists again. Gives the answer, or nothing when it failed.
  const send = (request, done) => request
    .then((answer) => { if (done) success(done); return answer; }, (failed) => { error(problem(failed)); })
    .then((answer) => { load(); return answer; });
  const showPassword = (name, answer) => answer && setShown({ name, password: answer.data.temporary_password });
  const roleChoices = (data?.roles || []).map((one) => ({ value: one.name, label: one.name }));
  const screenChoices = Object.entries(data?.screens || {}).map(([value, label]) => ({ value, label }));
  const actionChoices = Object.entries(data?.actions || {}).map(([value, label]) => ({ value, label }));
  // The admin role is a role like any other, except for what it always keeps (the Users screen).
  const forRole = (choices, one) => choices.map((choice) => ({ ...choice, disabled: one.name === data.admin_role && data.admin_keeps.includes(choice.value) }));

  const userColumns = [
    { title: "User", render: (_, user) => (
      <Space size={12}>
        <Avatar name={user.full_name || user.user_name} />
        <div><div style={{ fontWeight: 500 }}>{user.full_name || user.user_name}</div><Quiet style={{ fontSize: 12 }}>{user.user_name}</Quiet></div>
      </Space>) },
    { title: "Roles", render: (_, user) => (
      <Select mode="multiple" allowClear={false} value={user.roles} options={roleChoices} placeholder="No role"
              onChange={(roles) => send(axios.patch(`/api/users/${user.id}`, { roles }), "Roles saved.")} />) },
    { title: "Can log in", render: (_, user) => (
      <Space>
        <Switch checked={user.is_enabled} onChange={(is_enabled) => send(axios.patch(`/api/users/${user.id}`, { is_enabled }))} />
        {user.locked && <Tag color="red">Locked</Tag>}
        {user.must_change_password && <Tag color="gold">New password due</Tag>}
      </Space>) },
    { title: "", align: "right", render: (_, user) => (
      <Button type="link" onClick={() => send(axios.post(`/api/users/${user.id}/reset`)).then((answer) => showPassword(user.user_name, answer))}>
        Reset password
      </Button>) },
  ];
  const roleColumns = [
    { title: "Role", dataIndex: "name", width: "25%", render: (name) => <span style={{ fontWeight: 500 }}>{name}</span> },
    { title: "Users", dataIndex: "users", width: "15%" },
    { title: "May open", render: (_, one) => (
      <Select mode="multiple" allowClear={false} style={{ minWidth: 320 }} value={one.screens} options={forRole(screenChoices, one)} placeholder="No screen"
              onChange={(screens) => send(axios.put("/api/roles", { name: one.name, screens }), "Screens saved.")} />) },
    // Shown only when the app has actions (ACTIONS in backend/app/access.py).
    ...(actionChoices.length ? [{ title: "May do", render: (_, one) => (
      <Select mode="multiple" allowClear={false} style={{ minWidth: 320 }} value={one.actions} options={forRole(actionChoices, one)} placeholder="No action"
              onChange={(actions) => send(axios.put("/api/roles", { name: one.name, actions }), "Actions saved.")} />) }] : []),
  ];
  const addUser = (values) => send(axios.post("/api/users", values)).then((answer) => {
    if (answer) { setAdding(false); showPassword(values.user_name, answer); }
  });
  // Data access: shown only when the app names tables in DATA (backend/app/access.py).
  const tables = Object.entries(data?.data || {});
  const columnsOf = (table) => (data?.data[table]?.columns || []).map((value) => ({ value, label: value }));
  const SIGNS = [["=", "is"], ["!=", "is not"], ["in", "is one of (a, b, c)"], [">", "more than"], [">=", "at least"], ["<", "less than"], ["<=", "at most"],
                 ["contains", "contains"], ["starts_with", "starts with"], ["is_empty", "is empty"], ["not_empty", "is filled"]].map(([value, label]) => ({ value, label }));
  const limitText = ([column, sign, value]) => `${column} ${SIGNS.find((one) => one.value === sign)?.label.replace(" (a, b, c)", "") || sign} ${[].concat(value ?? []).join(", ")}`;
  const grantColumns = [
    { title: "Table", dataIndex: "table_name", render: (name) => <span style={{ fontWeight: 500 }}>{data.data[name]?.title || name}</span> },
    { title: "For", render: (_, one) => (one.role ? <Tag>{one.role}</Tag> : <Tag color="blue">{one.user_name}</Tag>) },
    { title: "Columns", render: (_, one) => (
      <>
        {(one.columns ? one.columns.join(", ") : "All columns") + (one.masked ? `. Masked: ${one.masked.join(", ")}` : "")}
        {one.unmatched.length > 0 && <Note type="warning" style={{ margin: "8px 0 0" }}
          text={`The table has no column ${one.unmatched.join(", ")}. Remove this access and add it again. A wrong name under Masked or Rows keeps the data closed until then.`} />}
      </>) },
    { title: "Rows", render: (_, one) => (one.rows ? one.rows.map(limitText).join(" and ") : "All rows") },
    { title: "", align: "right", render: (_, one) => <Button type="link" danger onClick={() => send(axios.delete(`/api/data-grants/${one.id}`), "Removed.")}>Remove</Button> },
  ];
  const addGrant = ({ table, who, columns, masked, rows }) => send(axios.post("/api/data-grants", {
    table, columns: columns || [], masked: masked || [], ...(who.startsWith("role:") ? { role: who.slice(5) } : { user_name: who.slice(5) }),
    rows: (rows || []).map((one) => [one.column, one.sign, one.sign === "in" ? (one.value || "").split(",").map((part) => part.trim()).filter(Boolean) : one.value ?? null]),
  }), "Data access saved.").then((answer) => answer && setGranting(false));
  const addRole = () => send(axios.put("/api/roles", { name: role, screens: [] }), "Role added.").then(() => setRole(""));

  return (
    <>
      <PageTitle title="Users" note="Who can log in, with which role, and which screens a role may open.">
        <Button type="primary" onClick={() => setAdding(true)}>Add user</Button>
      </PageTitle>
      <Panel flush><Table rows={data?.users} columns={userColumns} /></Panel>
      <Panel flush title="Roles and screens" extra={
        <Space.Compact>
          <TextField placeholder="New role" value={role} allowClear={false} onChange={(event) => setRole(event.target.value)} onPressEnter={addRole} />
          <Button disabled={!role.trim()} onClick={addRole}>Add role</Button>
        </Space.Compact>}>
        <Table rows={data?.roles} rowKey="name" columns={roleColumns} />
      </Panel>
      {tables.length > 0 && (
        <Panel flush title="Data access" extra={<Button onClick={() => { grantForm.resetFields(); setGranting(true); }}>Add data access</Button>}>
          <Table rows={data?.grants} columns={grantColumns} empty="No access given yet: nobody sees the data of these tables until a role or a user is added here." />
        </Panel>)}
      <Popup title="Add data access" open={granting} width={640} onClose={() => setGranting(false)}>
        <Form form={grantForm} layout="vertical" onFinish={addGrant}>
          <Form.Item name="table" label="Table" rules={[{ required: true, message: "Please choose." }]}>
            <Select allowClear={false} style={{ width: "100%" }} options={tables.map(([value, one]) => ({ value, label: one.title || value }))} />
          </Form.Item>
          <Form.Item name="who" label="For" extra="A role, or one user as the exception." rules={[{ required: true, message: "Please choose." }]}>
            <Select allowClear={false} style={{ width: "100%" }} options={[
              { label: "Roles", options: roleChoices.map((one) => ({ value: `role:${one.value}`, label: one.label })) },
              { label: "Users", options: (data?.users || []).map((one) => ({ value: `user:${one.user_name}`, label: one.full_name || one.user_name })) }]} />
          </Form.Item>
          <Form.Item name="columns" label="Columns" extra="Leave empty for all columns.">
            <Select mode="multiple" style={{ width: "100%" }} options={columnsOf(grantTable)} placeholder="All columns" />
          </Form.Item>
          <Form.Item name="masked" label="Masked columns" extra="Shown with only the last characters readable, for example XXXX4567.">
            <Select mode="multiple" style={{ width: "100%" }} options={columnsOf(grantTable)} placeholder="None" />
          </Form.Item>
          <Form.List name="rows">
            {(fields, { add, remove }) => (
              <Form.Item label="Rows" extra="Without a limit the rows are all seen. With several, a row must fit every one.">
                {fields.map((field) => (
                  <Space key={field.key} align="baseline" style={{ display: "flex" }}>
                    <Form.Item name={[field.name, "column"]} rules={[{ required: true, message: "Column" }]}><Select allowClear={false} style={{ width: 170 }} placeholder="Column" options={columnsOf(grantTable)} /></Form.Item>
                    <Form.Item name={[field.name, "sign"]} initialValue="="><Select allowClear={false} showSearch={false} style={{ width: 170 }} options={SIGNS} /></Form.Item>
                    <Form.Item name={[field.name, "value"]}><TextField placeholder="Value" /></Form.Item>
                    <Button type="link" danger onClick={() => remove(field.name)}>Remove</Button>
                  </Space>))}
                <Button onClick={() => add()}>Add a row limit</Button>
              </Form.Item>)}
          </Form.List>
          <Button type="primary" htmlType="submit" block>Save</Button>
        </Form>
      </Popup>
      <Popup title="Add user" open={adding} onClose={() => setAdding(false)}>
        <Form layout="vertical" onFinish={addUser}>
          <Form.Item name="user_name" label="User name" rules={[{ required: true, message: "Please fill this in." }]}><TextField autoFocus /></Form.Item>
          <Form.Item name="full_name" label="Name"><TextField /></Form.Item>
          <Form.Item name="roles" label="Roles" initialValue={[]}><Select mode="multiple" options={roleChoices} style={{ width: "100%" }} /></Form.Item>
          <Button type="primary" htmlType="submit" block>Add user</Button>
        </Form>
      </Popup>
      <Popup title={`Temporary password for ${shown?.name}`} open={!!shown} onClose={() => setShown(null)}>
        <Typography.Paragraph copyable code style={{ fontSize: 16 }}>{shown?.password}</Typography.Paragraph>
        <Typography.Paragraph type="secondary">It is shown only now. The first login asks for a new one.</Typography.Paragraph>
        <Button type="primary" onClick={() => setShown(null)}>Done</Button>
      </Popup>
    </>
  );
}
