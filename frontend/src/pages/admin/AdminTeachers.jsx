import { useCallback, useEffect, useState } from 'react';
import { Plus, Trash2, Briefcase } from 'lucide-react';
import api, { getErrorMessage } from '../../api/client';
import { useToast } from '../../hooks/useToast';
import Card from '../../components/Card';
import Button from '../../components/Button';
import FormInput from '../../components/FormInput';
import DataTable from '../../components/DataTable';
import Modal from '../../components/Modal';
import ConfirmDialog from '../../components/ConfirmDialog';
import ErrorAlert from '../../components/ErrorAlert';
import Badge from '../../components/Badge';

export default function AdminTeachers() {
  const { showToast } = useToast();
  const [teachers, setTeachers] = useState([]);
  const [pagination, setPagination] = useState(null);
  const [search, setSearch] = useState('');
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const [createOpen, setCreateOpen] = useState(false);
  const [workload, setWorkload] = useState(null);
  const [deleteTarget, setDeleteTarget] = useState(null);
  const [submitting, setSubmitting] = useState(false);
  const [form, setForm] = useState({
    fullName: '', email: '', phone: '', employeeCode: '', department: 'Computer Applications',
    qualification: 'M.Tech CSE', joiningDate: new Date().toISOString().slice(0, 10),
  });

  const load = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const res = await api.get('/teachers', { params: { search, page, limit: 10 } });
      setTeachers(res.data.data.items || []);
      setPagination(res.data.data.pagination);
    } catch (err) {
      setError(getErrorMessage(err));
    } finally {
      setLoading(false);
    }
  }, [search, page]);

  useEffect(() => {
    load();
  }, [load]);

  async function handleCreate(e) {
    e.preventDefault();
    setSubmitting(true);
    try {
      await api.post('/teachers', form);
      showToast('Teacher added successfully');
      setCreateOpen(false);
      load();
    } catch (err) {
      showToast(getErrorMessage(err), 'error');
    } finally {
      setSubmitting(false);
    }
  }

  async function viewWorkload(teacherId) {
    try {
      const res = await api.get(`/teachers/${teacherId}/workload`);
      setWorkload(res.data.data);
    } catch (err) {
      showToast(getErrorMessage(err), 'error');
    }
  }

  async function handleDelete() {
    setSubmitting(true);
    try {
      await api.delete(`/teachers/${deleteTarget.id}`);
      showToast('Teacher deleted permanently');
      setDeleteTarget(null);
      load();
    } catch (err) {
      showToast(getErrorMessage(err), 'error');
    } finally {
      setSubmitting(false);
    }
  }

  const columns = [
    { key: 'employee_code', label: 'Emp Code' },
    { key: 'full_name', label: 'Faculty Name' },
    { key: 'email', label: 'Email' },
    { key: 'department', label: 'Department' },
    { key: 'qualification', label: 'Qualification' },
    {
      key: 'weekly_periods',
      label: 'Workload',
      render: (r) => <Badge color="blue">{r.assignment_count} subjects / {r.weekly_periods} periods</Badge>,
    },
    {
      key: 'actions',
      label: 'Actions',
      render: (r) => (
        <div className="flex items-center gap-1">
          <Button size="sm" variant="ghost" onClick={() => viewWorkload(r.id)} title="View Workload">
            <Briefcase className="h-4 w-4 text-blue-600" />
          </Button>
          <Button size="sm" variant="ghost" onClick={() => setDeleteTarget(r)} title="Delete Teacher">
            <Trash2 className="h-4 w-4 text-red-600" />
          </Button>
        </div>
      ),
    },
  ];

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-xl font-bold text-slate-900">Faculty Management</h2>
          <p className="text-sm text-slate-500">Manage teacher profiles and inspect teaching workload</p>
        </div>
        <Button onClick={() => setCreateOpen(true)}>
          <Plus className="h-4 w-4" /> Add Teacher
        </Button>
      </div>

      <Card>
        <div className="mb-4 max-w-sm">
          <FormInput
            placeholder="Search by name, code, department..."
            value={search}
            onChange={(e) => { setSearch(e.target.value); setPage(1); }}
          />
        </div>
        <ErrorAlert message={error} onRetry={load} />
        <DataTable columns={columns} data={teachers} loading={loading} pagination={pagination} onPageChange={setPage} />
      </Card>

      <Modal open={createOpen} onClose={() => setCreateOpen(false)} title="Add Faculty Member">
        <form onSubmit={handleCreate} className="space-y-3">
          <FormInput label="Full Name" value={form.fullName} onChange={(e) => setForm({ ...form, fullName: e.target.value })} required />
          <FormInput label="Email" type="email" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} required />
          <FormInput label="Employee Code" value={form.employeeCode} onChange={(e) => setForm({ ...form, employeeCode: e.target.value })} required />
          <FormInput label="Department" value={form.department} onChange={(e) => setForm({ ...form, department: e.target.value })} required />
          <FormInput label="Qualification" value={form.qualification} onChange={(e) => setForm({ ...form, qualification: e.target.value })} required />
          <FormInput label="Joining Date" type="date" value={form.joiningDate} onChange={(e) => setForm({ ...form, joiningDate: e.target.value })} required />
          <div className="flex justify-end gap-2 pt-2">
            <Button variant="secondary" onClick={() => setCreateOpen(false)}>Cancel</Button>
            <Button type="submit" loading={submitting}>Save Teacher</Button>
          </div>
        </form>
      </Modal>

      <Modal open={Boolean(workload)} onClose={() => setWorkload(null)} title="Faculty Workload Summary" maxWidth="max-w-xl">
        {workload && (
          <div className="space-y-4 text-sm">
            <div className="flex justify-between rounded-lg bg-blue-50 p-3">
              <div>
                <p className="font-semibold text-blue-950">{workload.teacher?.full_name}</p>
                <p className="text-xs text-blue-700">{workload.teacher?.department}</p>
              </div>
              <div className="text-right">
                <p className="font-bold text-blue-900">{workload.weeklyPeriods} hrs/wk</p>
                <p className="text-xs text-blue-700">{workload.totalAssignedSubjects} assignments</p>
              </div>
            </div>
            <div className="space-y-2">
              {workload.assignments?.map((a) => (
                <div key={a.id} className="flex items-center justify-between rounded-lg border px-3 py-2 text-xs">
                  <span className="font-medium">{a.subject_code} — {a.subject_name}</span>
                  <Badge color="slate">{a.class_name} - {a.section_name}</Badge>
                </div>
              ))}
            </div>
          </div>
        )}
      </Modal>

      <ConfirmDialog
        open={Boolean(deleteTarget)}
        onClose={() => setDeleteTarget(null)}
        onConfirm={handleDelete}
        loading={submitting}
        title="Delete Teacher"
        message={`Permanently delete ${deleteTarget?.full_name} and their assignments/timetable from the database? This cannot be undone.`}
        confirmLabel="Delete"
      />
    </div>
  );
}
