import { useCallback, useEffect, useState } from 'react';
import { Plus, KeyRound, Trash2 } from 'lucide-react';
import api, { getErrorMessage } from '../../api/client';
import { useAuth } from '../../hooks/useAuth';
import { useToast } from '../../hooks/useToast';
import Card from '../../components/Card';
import Button from '../../components/Button';
import FormInput from '../../components/FormInput';
import Select from '../../components/Select';
import DataTable from '../../components/DataTable';
import Modal from '../../components/Modal';
import ConfirmDialog from '../../components/ConfirmDialog';
import Badge from '../../components/Badge';
import ErrorAlert from '../../components/ErrorAlert';

export default function AdminUsers() {
  const { user: currentUser } = useAuth();
  const { showToast } = useToast();
  const [users, setUsers] = useState([]);
  const [pagination, setPagination] = useState(null);
  const [search, setSearch] = useState('');
  const [role, setRole] = useState('');
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const [createOpen, setCreateOpen] = useState(false);
  const [resetTarget, setResetTarget] = useState(null);
  const [deleteTarget, setDeleteTarget] = useState(null);
  const [deleting, setDeleting] = useState(false);
  const [newPassword, setNewPassword] = useState('Demo@123');
  const [form, setForm] = useState({ fullName: '', email: '', password: 'Demo@123', role: 'admin', phone: '' });

  const load = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const res = await api.get('/users', { params: { search, role, page, limit: 10 } });
      setUsers(res.data.data.items || []);
      setPagination(res.data.data.pagination);
    } catch (err) {
      setError(getErrorMessage(err));
    } finally {
      setLoading(false);
    }
  }, [search, role, page]);

  useEffect(() => {
    load();
  }, [load]);

  async function handleCreate(e) {
    e.preventDefault();
    try {
      await api.post('/users', form);
      showToast('User created');
      setCreateOpen(false);
      load();
    } catch (err) {
      showToast(getErrorMessage(err), 'error');
    }
  }

  async function toggleStatus(u) {
    try {
      await api.patch(`/users/${u.id}/status`, { isActive: !u.is_active });
      showToast(`User ${!u.is_active ? 'activated' : 'deactivated'}`);
      load();
    } catch (err) {
      showToast(getErrorMessage(err), 'error');
    }
  }

  async function handleResetPassword(e) {
    e.preventDefault();
    try {
      await api.patch(`/users/${resetTarget.id}/reset-password`, { newPassword });
      showToast('Password reset successfully');
      setResetTarget(null);
    } catch (err) {
      showToast(getErrorMessage(err), 'error');
    }
  }

  async function handleDelete() {
    setDeleting(true);
    try {
      await api.delete(`/users/${deleteTarget.id}`);
      showToast('User deleted permanently');
      setDeleteTarget(null);
      load();
    } catch (err) {
      showToast(getErrorMessage(err), 'error');
    } finally {
      setDeleting(false);
    }
  }

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-xl font-bold text-slate-900">User Accounts</h2>
          <p className="text-sm text-slate-500">Create accounts, toggle active status, reset passwords, and delete users</p>
        </div>
        <Button onClick={() => setCreateOpen(true)}><Plus className="h-4 w-4" /> Create User</Button>
      </div>

      <Card>
        <div className="mb-4 grid gap-3 sm:grid-cols-2 max-w-lg">
          <FormInput placeholder="Search name or email..." value={search} onChange={(e) => { setSearch(e.target.value); setPage(1); }} />
          <Select
            placeholder="All Roles"
            value={role}
            onChange={(e) => { setRole(e.target.value); setPage(1); }}
            options={[
              { value: 'admin', label: 'Admin' },
              { value: 'teacher', label: 'Teacher' },
              { value: 'student', label: 'Student' },
              { value: 'parent', label: 'Parent' },
            ]}
          />
        </div>
        <ErrorAlert message={error} onRetry={load} />
        <DataTable
          loading={loading}
          data={users}
          pagination={pagination}
          onPageChange={setPage}
          columns={[
            { key: 'full_name', label: 'Name' },
            { key: 'email', label: 'Email' },
            { key: 'role', label: 'Role', render: (r) => <Badge color="blue">{r.role}</Badge> },
            { key: 'is_active', label: 'Status', render: (r) => <Badge color={r.is_active ? 'green' : 'red'}>{r.is_active ? 'Active' : 'Inactive'}</Badge> },
            {
              key: 'actions',
              label: 'Actions',
              render: (r) => (
                <div className="flex items-center gap-2">
                  <Button size="sm" variant="secondary" onClick={() => toggleStatus(r)}>
                    {r.is_active ? 'Deactivate' : 'Activate'}
                  </Button>
                  <Button size="sm" variant="ghost" onClick={() => { setResetTarget(r); setNewPassword('Demo@123'); }} title="Reset password">
                    <KeyRound className="h-4 w-4" />
                  </Button>
                  {r.id !== currentUser?.id && (
                    <Button size="sm" variant="ghost" onClick={() => setDeleteTarget(r)} title="Delete user">
                      <Trash2 className="h-4 w-4 text-red-600" />
                    </Button>
                  )}
                </div>
              ),
            },
          ]}
        />
      </Card>

      <Modal open={createOpen} onClose={() => setCreateOpen(false)} title="Create User Account">
        <form onSubmit={handleCreate} className="space-y-3">
          <FormInput label="Full Name" value={form.fullName} onChange={(e) => setForm({ ...form, fullName: e.target.value })} required />
          <FormInput label="Email" type="email" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} required />
          <FormInput label="Password" type="password" value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} required />
          <Select label="Role" value={form.role} onChange={(e) => setForm({ ...form, role: e.target.value })} options={[{ value: 'admin', label: 'Admin' }, { value: 'teacher', label: 'Teacher' }, { value: 'student', label: 'Student' }, { value: 'parent', label: 'Parent' }]} />
          <div className="flex justify-end gap-2 pt-2">
            <Button variant="secondary" onClick={() => setCreateOpen(false)}>Cancel</Button>
            <Button type="submit">Create User</Button>
          </div>
        </form>
      </Modal>

      <Modal open={Boolean(resetTarget)} onClose={() => setResetTarget(null)} title={`Reset Password — ${resetTarget?.full_name}`}>
        <form onSubmit={handleResetPassword} className="space-y-3">
          <FormInput label="New Password" type="password" value={newPassword} onChange={(e) => setNewPassword(e.target.value)} required />
          <div className="flex justify-end gap-2 pt-2">
            <Button variant="secondary" onClick={() => setResetTarget(null)}>Cancel</Button>
            <Button type="submit">Reset Password</Button>
          </div>
        </form>
      </Modal>

      <ConfirmDialog
        open={Boolean(deleteTarget)}
        onClose={() => setDeleteTarget(null)}
        onConfirm={handleDelete}
        loading={deleting}
        title="Delete User"
        message={`Permanently delete ${deleteTarget?.full_name} (${deleteTarget?.role}) from the database? This cannot be undone.`}
        confirmLabel="Delete"
      />
    </div>
  );
}
