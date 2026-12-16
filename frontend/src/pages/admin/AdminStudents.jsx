import { useCallback, useEffect, useState } from 'react';
import { Plus, Upload, Trash2, Edit2, Eye } from 'lucide-react';
import api, { getErrorMessage } from '../../api/client';
import { useToast } from '../../hooks/useToast';
import Card from '../../components/Card';
import Button from '../../components/Button';
import FormInput from '../../components/FormInput';
import Select from '../../components/Select';
import DataTable from '../../components/DataTable';
import Modal from '../../components/Modal';
import ConfirmDialog from '../../components/ConfirmDialog';
import ErrorAlert from '../../components/ErrorAlert';
import Badge from '../../components/Badge';

const SAMPLE_CSV = `full_name,email,admission_no,roll_no,class_code,section_name,gender,phone,guardian_name,guardian_email,relationship
Riya Kulkarni,riya.new@edutrack.edu,ADM2026099,09,MCA-S1,A,Female,9811112233,Suresh Kulkarni,suresh.p@edutrack.edu,Father`;

export default function AdminStudents() {
  const { showToast } = useToast();
  const [students, setStudents] = useState([]);
  const [pagination, setPagination] = useState(null);
  const [classes, setClasses] = useState([]);
  const [sections, setSections] = useState([]);
  const [filters, setFilters] = useState({ search: '', classId: '', sectionId: '', page: 1 });
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const [admitOpen, setAdmitOpen] = useState(false);
  const [admitError, setAdmitError] = useState('');
  const [editStudent, setEditStudent] = useState(null);
  const [viewStudent, setViewStudent] = useState(null);
  const [deleteTarget, setDeleteTarget] = useState(null);
  const [csvOpen, setCsvOpen] = useState(false);
  const [csvText, setCsvText] = useState('');
  const [csvReport, setCsvReport] = useState(null);
  const [submitting, setSubmitting] = useState(false);

  const [form, setForm] = useState({
    fullName: '', email: '', phone: '', admissionNo: '', rollNo: '',
    classId: '', sectionId: '', gender: 'Male', dateOfBirth: '',
    admissionDate: new Date().toISOString().slice(0, 10),
    guardianName: '', guardianEmail: '', relationship: 'Father',
  });

  const fetchDropdowns = useCallback(async () => {
    try {
      const [cRes, sRes] = await Promise.all([
        api.get('/academics/classes'),
        api.get('/academics/sections'),
      ]);
      setClasses(cRes.data.data || []);
      setSections(sRes.data.data || []);
    } catch {
      // handled in main load
    }
  }, []);

  const loadStudents = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const res = await api.get('/students', { params: { ...filters, limit: 10 } });
      setStudents(res.data.data.items || []);
      setPagination(res.data.data.pagination);
    } catch (err) {
      setError(getErrorMessage(err));
    } finally {
      setLoading(false);
    }
  }, [filters]);

  useEffect(() => {
    fetchDropdowns();
  }, [fetchDropdowns]);

  useEffect(() => {
    loadStudents();
  }, [loadStudents]);

  const filteredSections = sections.filter(
    (s) => !form.classId || Number(s.class_id) === Number(form.classId)
  );

  function openAdmitModal() {
    setAdmitError('');
    const randomSuffix = String(Math.floor(100 + Math.random() * 900));
    setForm({
      fullName: '',
      email: '',
      phone: '',
      admissionNo: `ADM2026${randomSuffix}`,
      rollNo: '',
      classId: classes[0] ? String(classes[0].id) : '',
      sectionId: '',
      gender: 'Male',
      dateOfBirth: '',
      admissionDate: new Date().toISOString().slice(0, 10),
      guardianName: '',
      guardianEmail: '',
      relationship: 'Father',
    });
    setAdmitOpen(true);
  }

  async function handleAdmit(e) {
    e.preventDefault();
    setAdmitError('');
    setSubmitting(true);
    try {
      const payload = {
        fullName: form.fullName,
        email: form.email,
        phone: form.phone || null,
        admissionNo: form.admissionNo,
        rollNo: form.rollNo,
        classId: Number(form.classId),
        sectionId: Number(form.sectionId),
        gender: form.gender,
        dateOfBirth: form.dateOfBirth || null,
        admissionDate: form.admissionDate,
      };
      if (form.guardianEmail) {
        payload.guardian = {
          fullName: form.guardianName || 'Parent',
          email: form.guardianEmail,
          relationship: form.relationship,
        };
      }
      await api.post('/students', payload);
      showToast('Student admitted successfully');
      setAdmitOpen(false);
      loadStudents();
    } catch (err) {
      const msg = getErrorMessage(err);
      setAdmitError(msg);
      showToast(msg, 'error');
    } finally {
      setSubmitting(false);
    }
  }

  async function handleUpdate(e) {
    e.preventDefault();
    setSubmitting(true);
    try {
      await api.put(`/students/${editStudent.id}`, {
        fullName: form.fullName,
        phone: form.phone || null,
        rollNo: form.rollNo,
        classId: Number(form.classId),
        sectionId: Number(form.sectionId),
        gender: form.gender,
        dateOfBirth: form.dateOfBirth || null,
      });
      showToast('Student updated');
      setEditStudent(null);
      loadStudents();
    } catch (err) {
      showToast(getErrorMessage(err), 'error');
    } finally {
      setSubmitting(false);
    }
  }

  async function handleDelete() {
    setSubmitting(true);
    try {
      await api.delete(`/students/${deleteTarget.id}`);
      showToast('Student deleted permanently');
      setDeleteTarget(null);
      loadStudents();
    } catch (err) {
      showToast(getErrorMessage(err), 'error');
    } finally {
      setSubmitting(false);
    }
  }

  async function handleBulkImport(e) {
    e.preventDefault();
    setSubmitting(true);
    setCsvReport(null);
    try {
      const res = await api.post('/students/bulk-import', { csvText });
      setCsvReport(res.data.data);
      showToast(`Imported ${res.data.data.createdCount} student(s)`);
      loadStudents();
    } catch (err) {
      showToast(getErrorMessage(err), 'error');
    } finally {
      setSubmitting(false);
    }
  }

  async function openView(row) {
    try {
      const res = await api.get(`/students/${row.id}`);
      setViewStudent(res.data.data);
    } catch (err) {
      showToast(getErrorMessage(err), 'error');
    }
  }

  function openEdit(row) {
    setForm({
      ...form,
      fullName: row.full_name,
      phone: row.phone || '',
      rollNo: row.roll_no,
      classId: String(row.class_id),
      sectionId: String(row.section_id),
      gender: row.gender || 'Male',
      dateOfBirth: row.date_of_birth ? String(row.date_of_birth).slice(0, 10) : '',
    });
    setEditStudent(row);
  }

  const columns = [
    { key: 'admission_no', label: 'Adm No' },
    { key: 'full_name', label: 'Student Name' },
    { key: 'email', label: 'Email' },
    {
      key: 'class_name',
      label: 'Class & Section',
      render: (r) => <Badge color="blue">{r.class_name} - {r.section_name}</Badge>,
    },
    { key: 'roll_no', label: 'Roll No' },
    {
      key: 'actions',
      label: 'Actions',
      render: (r) => (
        <div className="flex items-center gap-1">
          <Button size="sm" variant="ghost" onClick={() => openView(r)} title="View details">
            <Eye className="h-4 w-4" />
          </Button>
          <Button size="sm" variant="ghost" onClick={() => openEdit(r)} title="Edit student">
            <Edit2 className="h-4 w-4" />
          </Button>
          <Button size="sm" variant="ghost" onClick={() => setDeleteTarget(r)} title="Delete Student">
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
          <h2 className="text-xl font-bold text-slate-900">Students Management</h2>
          <p className="text-sm text-slate-500">Admit students, link guardians, or bulk import via CSV</p>
        </div>
        <div className="flex gap-2">
          <Button variant="secondary" onClick={() => { setCsvOpen(true); setCsvReport(null); }}>
            <Upload className="h-4 w-4" /> Bulk CSV Import
          </Button>
          <Button onClick={openAdmitModal}>
            <Plus className="h-4 w-4" /> Admit Student
          </Button>
        </div>
      </div>

      <Card>
        <div className="mb-4 grid gap-3 sm:grid-cols-3">
          <FormInput
            placeholder="Search by name, email, admission no..."
            value={filters.search}
            onChange={(e) => setFilters({ ...filters, search: e.target.value, page: 1 })}
          />
          <Select
            placeholder="All Classes"
            value={filters.classId}
            onChange={(e) => setFilters({ ...filters, classId: e.target.value, sectionId: '', page: 1 })}
            options={classes.map((c) => ({ value: c.id, label: c.name }))}
          />
          <Select
            placeholder="All Sections"
            value={filters.sectionId}
            onChange={(e) => setFilters({ ...filters, sectionId: e.target.value, page: 1 })}
            options={sections
              .filter((s) => !filters.classId || Number(s.class_id) === Number(filters.classId))
              .map((s) => ({ value: s.id, label: `${s.class_name} - ${s.name}` }))}
          />
        </div>

        <ErrorAlert message={error} onRetry={loadStudents} />
        <DataTable
          columns={columns}
          data={students}
          loading={loading}
          pagination={pagination}
          onPageChange={(page) => setFilters({ ...filters, page })}
        />
      </Card>

      {/* Admit Modal */}
      <Modal open={admitOpen} onClose={() => setAdmitOpen(false)} title="Admit New Student" maxWidth="max-w-2xl">
        <form onSubmit={handleAdmit} className="space-y-4">
          {admitError && (
            <div className="rounded-xl border border-red-200 bg-red-50 px-3.5 py-2.5 text-xs font-medium text-red-700">
              {admitError}
            </div>
          )}
          <div className="grid gap-3 sm:grid-cols-2">
            <FormInput label="Full Name" value={form.fullName} onChange={(e) => setForm({ ...form, fullName: e.target.value })} required />
            <FormInput label="Email" type="email" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} required />
            <FormInput label="Admission No" value={form.admissionNo} onChange={(e) => setForm({ ...form, admissionNo: e.target.value })} required />
            <FormInput label="Roll No" value={form.rollNo} onChange={(e) => setForm({ ...form, rollNo: e.target.value })} required />
            <Select
              label="Class"
              placeholder="Select class"
              value={form.classId}
              onChange={(e) => setForm({ ...form, classId: e.target.value, sectionId: '' })}
              options={classes.map((c) => ({ value: c.id, label: c.name }))}
              required
            />
            <Select
              label="Section"
              placeholder="Select section"
              value={form.sectionId}
              onChange={(e) => setForm({ ...form, sectionId: e.target.value })}
              options={filteredSections.map((s) => ({ value: s.id, label: s.name }))}
              required
            />
            <Select
              label="Gender"
              value={form.gender}
              onChange={(e) => setForm({ ...form, gender: e.target.value })}
              options={[{ value: 'Male', label: 'Male' }, { value: 'Female', label: 'Female' }, { value: 'Other', label: 'Other' }]}
            />
            <FormInput label="Phone" value={form.phone} onChange={(e) => setForm({ ...form, phone: e.target.value })} />
          </div>
          <div className="border-t pt-3">
            <p className="mb-2 text-xs font-semibold text-slate-700">Guardian Details (Optional)</p>
            <div className="grid gap-3 sm:grid-cols-3">
              <FormInput label="Guardian Name" value={form.guardianName} onChange={(e) => setForm({ ...form, guardianName: e.target.value })} />
              <FormInput label="Guardian Email" type="email" value={form.guardianEmail} onChange={(e) => setForm({ ...form, guardianEmail: e.target.value })} />
              <Select
                label="Relationship"
                value={form.relationship}
                onChange={(e) => setForm({ ...form, relationship: e.target.value })}
                options={[{ value: 'Father', label: 'Father' }, { value: 'Mother', label: 'Mother' }, { value: 'Guardian', label: 'Guardian' }]}
              />
            </div>
          </div>
          <div className="flex justify-end gap-2">
            <Button variant="secondary" onClick={() => setAdmitOpen(false)}>Cancel</Button>
            <Button type="submit" loading={submitting}>Admit Student</Button>
          </div>
        </form>
      </Modal>

      {/* Edit Modal */}
      <Modal open={Boolean(editStudent)} onClose={() => setEditStudent(null)} title="Edit Student">
        <form onSubmit={handleUpdate} className="space-y-3">
          <FormInput label="Full Name" value={form.fullName} onChange={(e) => setForm({ ...form, fullName: e.target.value })} required />
          <FormInput label="Phone" value={form.phone} onChange={(e) => setForm({ ...form, phone: e.target.value })} />
          <FormInput label="Roll No" value={form.rollNo} onChange={(e) => setForm({ ...form, rollNo: e.target.value })} required />
          <Select
            label="Class"
            value={form.classId}
            onChange={(e) => setForm({ ...form, classId: e.target.value, sectionId: '' })}
            options={classes.map((c) => ({ value: c.id, label: c.name }))}
            required
          />
          <Select
            label="Section"
            value={form.sectionId}
            onChange={(e) => setForm({ ...form, sectionId: e.target.value })}
            options={filteredSections.map((s) => ({ value: s.id, label: s.name }))}
            required
          />
          <div className="flex justify-end gap-2 pt-2">
            <Button variant="secondary" onClick={() => setEditStudent(null)}>Cancel</Button>
            <Button type="submit" loading={submitting}>Save Changes</Button>
          </div>
        </form>
      </Modal>

      {/* View Modal */}
      <Modal open={Boolean(viewStudent)} onClose={() => setViewStudent(null)} title="Student Profile">
        {viewStudent && (
          <div className="space-y-4 text-sm">
            <div className="grid grid-cols-2 gap-3">
              <div><span className="text-xs text-slate-500">Name</span><p className="font-semibold">{viewStudent.full_name}</p></div>
              <div><span className="text-xs text-slate-500">Admission No</span><p className="font-semibold">{viewStudent.admission_no}</p></div>
              <div><span className="text-xs text-slate-500">Class</span><p className="font-semibold">{viewStudent.class_name} - {viewStudent.section_name}</p></div>
              <div><span className="text-xs text-slate-500">Email</span><p className="font-semibold">{viewStudent.email}</p></div>
            </div>
            <div>
              <p className="font-semibold text-slate-800 mb-2">Linked Guardians</p>
              {viewStudent.guardians?.length ? (
                <ul className="space-y-1.5">
                  {viewStudent.guardians.map((g) => (
                    <li key={g.id} className="rounded-lg border p-2.5 text-xs">
                      <span className="font-semibold">{g.full_name}</span> ({g.relationship}) — {g.email}
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="text-xs text-slate-500">No guardian linked yet.</p>
              )}
            </div>
          </div>
        )}
      </Modal>

      {/* CSV Import Modal */}
      <Modal open={csvOpen} onClose={() => setCsvOpen(false)} title="Bulk Student CSV Import" maxWidth="max-w-2xl">
        <form onSubmit={handleBulkImport} className="space-y-4">
          <div className="flex items-center justify-between text-xs text-slate-600">
            <span>Required: full_name, email, admission_no, roll_no, class_code, section_name</span>
            <button type="button" onClick={() => setCsvText(SAMPLE_CSV)} className="text-blue-600 underline">
              Load Sample CSV
            </button>
          </div>
          <textarea
            rows={6}
            value={csvText}
            onChange={(e) => setCsvText(e.target.value)}
            placeholder="Paste CSV rows here..."
            className="w-full rounded-lg border border-slate-300 p-3 font-mono text-xs focus:border-blue-500 focus:outline-none"
            required
          />
          {csvReport && (
            <div className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs space-y-2">
              <p className="font-semibold">
                Processed: {csvReport.totalRows} | Created: {csvReport.createdCount} | Failed: {csvReport.failedCount}
              </p>
              {csvReport.errors?.length > 0 && (
                <ul className="max-h-32 overflow-y-auto space-y-1 text-red-700">
                  {csvReport.errors.map((err, i) => (
                    <li key={i}>Row {err.row} ({err.email || err.admissionNo}): {err.error}</li>
                  ))}
                </ul>
              )}
            </div>
          )}
          <div className="flex justify-end gap-2">
            <Button variant="secondary" onClick={() => setCsvOpen(false)}>Close</Button>
            <Button type="submit" loading={submitting}>Import Students</Button>
          </div>
        </form>
      </Modal>

      <ConfirmDialog
        open={Boolean(deleteTarget)}
        onClose={() => setDeleteTarget(null)}
        onConfirm={handleDelete}
        loading={submitting}
        title="Delete Student"
        message={`Permanently delete ${deleteTarget?.full_name} and all their records from the database? This cannot be undone.`}
        confirmLabel="Delete"
      />
    </div>
  );
}
