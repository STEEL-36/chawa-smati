import { useMemo, useState } from "react";
import {
  Alert, Box, Button, Card, CardContent, Chip, MenuItem, Stack, TextField, Typography,
} from "@mui/material";
import AddIcon from "@mui/icons-material/Add";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import PageHeader from "@/components/PageHeader";
import SectionTabs from "@/components/SectionTabs";
import DataTable from "@/components/DataTable";
import PersonOffIcon from "@mui/icons-material/PersonOff";
import {
  addAppraisal, addApplicant, addContract, addDepartment, addEmployee, addJobPosting,
  approveHrClaim, approveLeave, createPayroll, deleteDepartment, fetchAppraisals,
  fetchAttendance, fetchApplicants, fetchContracts, fetchDepartments, fetchEmployees, fetchHrClaims,
  fetchJobPostings, fetchLeaveRequests, fetchLeaveTypes, fetchPayrollRuns, fetchPayslips,
  generatePayslips, logAttendance, rejectHrClaim, rejectLeave, requestLeave,
  submitHrClaim, terminateEmployee, updateApplicantStage, updateEmployee,
} from "@/services/hr";
import { apiErrorMessage, formatMoney } from "@/utils/format";
import { useAuthStore } from "@/store/authStore";
import {
  invalidateAfterClaim,
  invalidateAfterHrFinance,
  invalidateAfterLeave,
} from "@/utils/queryInvalidation";

const APPLICANT_STAGES = ["new", "screening", "interview", "offer", "hired", "rejected"];
const CLAIM_CATEGORIES = ["Transport", "Meals", "Accommodation", "Supplies", "Other"];
const CLAIM_APPROVER_ROLES = new Set(["admin", "manager", "accountant"]);
const CONTRACT_TYPES = ["permanent", "contract", "parttime"];
const ATT_STATUSES = ["present", "absent", "late", "half-day"];

function todayISO() {
  return new Date().toISOString().slice(0, 10);
}

function mutError(err: unknown): string {
  return apiErrorMessage(err);
}

export default function HrPage() {
  const qc = useQueryClient();
  const role = useAuthStore((s) => s.role);
  const canApproveClaims = CLAIM_APPROVER_ROLES.has(String(role || "").toLowerCase());
  const [editingEmpId, setEditingEmpId] = useState<number | null>(null);
  const [empForm, setEmpForm] = useState({
    first_name: "", last_name: "", email: "", phone: "", job_title: "", salary: 0,
    department_id: "" as string | number, hire_date: new Date().toISOString().slice(0, 10),
  });
  const [deptName, setDeptName] = useState("");
  const [contractForm, setContractForm] = useState({
    employee_id: "", type: "permanent", start_date: new Date().toISOString().slice(0, 10),
    end_date: "", salary: 0, notes: "",
  });
  const [attForm, setAttForm] = useState({
    employee_id: "", date: new Date().toISOString().slice(0, 10),
    check_in: "09:00", check_out: "17:00", status: "present", notes: "",
  });
  const [leaveForm, setLeaveForm] = useState({
    employee_id: "", leave_type_id: "", start_date: todayISO(), end_date: todayISO(), reason: "",
  });
  const [payrollPeriod, setPayrollPeriod] = useState(new Date().toISOString().slice(0, 7));
  const [expandedPayroll, setExpandedPayroll] = useState<number | null>(null);
  const [jobForm, setJobForm] = useState({ title: "", description: "", requirements: "", department_id: "" });
  const [selectedJob, setSelectedJob] = useState<number | null>(null);
  const [applicantForm, setApplicantForm] = useState({ name: "", email: "", phone: "", notes: "" });
  const [appraisalForm, setAppraisalForm] = useState({
    employee_id: "", period: "2026-Q1", score: 0, feedback: "",
  });
  const [claimForm, setClaimForm] = useState({
    employee_id: "", title: "", amount: 0, category: "Other",
    claim_date: new Date().toISOString().slice(0, 10), receipt_note: "",
  });
  const [errMsg, setErrMsg] = useState("");
  const [msg, setMsg] = useState("");
  const [msgType, setMsgType] = useState<"success" | "error">("success");

  const invalidate = () => qc.invalidateQueries({ queryKey: ["hr"] });
  const invalidateFinance = () => invalidateAfterHrFinance(qc);
  const invalidateLeave = () => invalidateAfterLeave(qc);
  const invalidateClaim = () => invalidateAfterClaim(qc);
  const onMutError = (err: unknown) => {
    setMsgType("error");
    setErrMsg(mutError(err));
    setMsg("");
  };
  const onMutOk = (text: string) => {
    setMsgType("success");
    setMsg(text);
    setErrMsg("");
  };

  const empQ = useQuery({ queryKey: ["hr", "employees"], queryFn: () => fetchEmployees("active") });
  const allEmpQ = useQuery({ queryKey: ["hr", "employees-all"], queryFn: () => fetchEmployees("") });
  const deptQ = useQuery({ queryKey: ["hr", "departments"], queryFn: fetchDepartments });
  const leaveQ = useQuery({ queryKey: ["hr", "leave"], queryFn: () => fetchLeaveRequests() });
  const leaveTypesQ = useQuery({ queryKey: ["hr", "leave-types"], queryFn: fetchLeaveTypes });
  const contractsQ = useQuery({ queryKey: ["hr", "contracts"], queryFn: fetchContracts });
  const attQ = useQuery({
    queryKey: ["hr", "attendance"],
    // Flet: unfiltered recent attendance (API caps to 30 when no month)
    queryFn: () => fetchAttendance(),
  });
  const payrollQ = useQuery({ queryKey: ["hr", "payroll"], queryFn: fetchPayrollRuns });
  const payslipQ = useQuery({
    queryKey: ["hr", "payslips", expandedPayroll],
    queryFn: () => fetchPayslips(expandedPayroll!),
    enabled: !!expandedPayroll,
  });
  const jobsQ = useQuery({ queryKey: ["hr", "jobs"], queryFn: () => fetchJobPostings() });
  const applicantsQ = useQuery({
    queryKey: ["hr", "applicants", selectedJob],
    queryFn: () => fetchApplicants(selectedJob!),
    enabled: !!selectedJob,
  });
  const appraisalsQ = useQuery({ queryKey: ["hr", "appraisals"], queryFn: () => fetchAppraisals() });
  const claimsQ = useQuery({ queryKey: ["hr", "claims"], queryFn: () => fetchHrClaims() });

  const employees = (empQ.data as Record<string, unknown>[]) ?? [];
  const allEmployees = (allEmpQ.data as Record<string, unknown>[]) ?? [];
  const departments = (deptQ.data as Record<string, unknown>[]) ?? [];
  const deptMap = useMemo(
    () => Object.fromEntries(departments.map((d) => [(d as { id: number }).id, d.name])),
    [departments],
  );

  const empOptions = allEmployees.map((e) => ({
    id: (e as { id: number }).id,
    label: `${(e as { first_name?: string }).first_name ?? ""} ${(e as { last_name?: string }).last_name ?? ""}`.trim(),
  }));

  const createEmp = useMutation({
    mutationFn: () => editingEmpId
      ? updateEmployee(editingEmpId, {
          ...empForm,
          department_id: empForm.department_id ? Number(empForm.department_id) : null,
          salary: Number(empForm.salary),
        })
      : addEmployee({
          ...empForm,
          department_id: empForm.department_id ? Number(empForm.department_id) : null,
          salary: Number(empForm.salary),
        }),
    onSuccess: () => {
      invalidateFinance();
      setEditingEmpId(null);
      setEmpForm({
        first_name: "", last_name: "", email: "", phone: "", job_title: "", salary: 0,
        department_id: "", hire_date: todayISO(),
      });
      onMutOk(editingEmpId ? "Employee updated." : "Employee added.");
    },
    onError: onMutError,
  });
  const termMut = useMutation({
    mutationFn: terminateEmployee,
    onSuccess: () => { invalidateFinance(); onMutOk("Employee terminated."); },
    onError: onMutError,
  });

  const openEditEmp = (r: Record<string, unknown>) => {
    setEditingEmpId(Number(r.id));
    setEmpForm({
      first_name: String(r.first_name ?? ""),
      last_name: String(r.last_name ?? ""),
      email: String(r.email ?? ""),
      phone: String(r.phone ?? ""),
      job_title: String(r.job_title ?? ""),
      salary: Number(r.salary ?? 0),
      department_id: (r.department_id as string | number) ?? "",
      hire_date: String(r.hire_date ?? todayISO()).slice(0, 10),
    });
    // Inline panel — scroll into view via state only (no dialog)
  };
  const addDeptMut = useMutation({
    mutationFn: () => addDepartment(deptName),
    onSuccess: () => { invalidate(); setDeptName(""); onMutOk("Department created."); },
    onError: onMutError,
  });
  const delDeptMut = useMutation({
    mutationFn: deleteDepartment,
    onSuccess: () => { invalidate(); onMutOk("Department deleted."); },
    onError: onMutError,
  });
  const addContractMut = useMutation({
    mutationFn: () => addContract({
      employee_id: Number(contractForm.employee_id),
      type: contractForm.type,
      start_date: contractForm.start_date,
      end_date: contractForm.end_date || null,
      salary: Number(contractForm.salary),
      notes: contractForm.notes,
    }),
    onSuccess: () => {
      invalidateFinance();
      setContractForm({
        employee_id: "", type: "permanent", start_date: todayISO(), end_date: "", salary: 0, notes: "",
      });
      onMutOk("Contract saved.");
    },
    onError: onMutError,
  });
  const attMut = useMutation({
    mutationFn: () => logAttendance({
      employee_id: Number(attForm.employee_id),
      date: attForm.date,
      check_in: `${attForm.date}T${attForm.check_in}:00`,
      check_out: `${attForm.date}T${attForm.check_out}:00`,
      status: attForm.status,
      notes: attForm.notes,
    }),
    onSuccess: () => { invalidate(); onMutOk("Attendance logged."); },
    onError: onMutError,
  });
  const leaveMut = useMutation({
    mutationFn: () => requestLeave({
      employee_id: Number(leaveForm.employee_id),
      leave_type_id: Number(leaveForm.leave_type_id),
      start_date: leaveForm.start_date,
      end_date: leaveForm.end_date,
      reason: leaveForm.reason,
    }),
    onSuccess: () => {
      invalidateLeave();
      setLeaveForm({
        employee_id: "", leave_type_id: "", start_date: todayISO(), end_date: todayISO(), reason: "",
      });
      onMutOk("Leave request submitted.");
    },
    onError: onMutError,
  });
  const approveLeaveMut = useMutation({
    mutationFn: approveLeave,
    onSuccess: () => { invalidateLeave(); onMutOk("Leave approved."); },
    onError: onMutError,
  });
  const rejectLeaveMut = useMutation({
    mutationFn: rejectLeave,
    onSuccess: () => { invalidateLeave(); onMutOk("Leave rejected."); },
    onError: onMutError,
  });
  const payrollMut = useMutation({
    mutationFn: () => createPayroll(payrollPeriod, true),
    onSuccess: (run) => {
      invalidateFinance();
      const id = (run as { id?: number })?.id;
      if (id) setExpandedPayroll(id);
      onMutOk("Payroll run created with payslips.");
    },
    onError: onMutError,
  });
  const payslipMut = useMutation({
    mutationFn: () => generatePayslips(expandedPayroll!),
    onSuccess: () => { invalidateFinance(); payslipQ.refetch(); onMutOk("Payslips regenerated."); },
    onError: onMutError,
  });
  const jobMut = useMutation({
    mutationFn: () => addJobPosting({
      ...jobForm,
      department_id: jobForm.department_id ? Number(jobForm.department_id) : null,
    }),
    onSuccess: () => {
      invalidate();
      setJobForm({ title: "", description: "", requirements: "", department_id: "" });
      onMutOk("Job posting created.");
    },
    onError: onMutError,
  });
  const applicantMut = useMutation({
    mutationFn: () => addApplicant(selectedJob!, applicantForm),
    onSuccess: () => {
      invalidate();
      applicantsQ.refetch();
      setApplicantForm({ name: "", email: "", phone: "", notes: "" });
      onMutOk("Applicant added.");
    },
    onError: onMutError,
  });
  const stageMut = useMutation({
    mutationFn: ({ id, stage }: { id: number; stage: string }) => updateApplicantStage(id, stage),
    onSuccess: () => { applicantsQ.refetch(); onMutOk("Applicant stage updated."); },
    onError: onMutError,
  });
  const appraisalMut = useMutation({
    mutationFn: () => addAppraisal({
      employee_id: Number(appraisalForm.employee_id),
      period: appraisalForm.period,
      score: Number(appraisalForm.score),
      feedback: appraisalForm.feedback,
    }),
    onSuccess: () => {
      invalidate();
      setAppraisalForm({ employee_id: "", period: "2026-Q1", score: 0, feedback: "" });
      onMutOk("Appraisal recorded.");
    },
    onError: onMutError,
  });
  const claimMut = useMutation({
    mutationFn: () => submitHrClaim({
      ...claimForm,
      employee_id: Number(claimForm.employee_id),
      amount: Number(claimForm.amount),
    }),
    onSuccess: () => {
      invalidateClaim();
      setClaimForm({
        employee_id: "", title: "", amount: 0, category: "Other",
        claim_date: todayISO(), receipt_note: "",
      });
      onMutOk("Claim submitted.");
    },
    onError: onMutError,
  });
  const approveClaimMut = useMutation({
    mutationFn: approveHrClaim,
    onSuccess: () => { invalidateClaim(); onMutOk("Claim approved."); },
    onError: onMutError,
  });
  const rejectClaimMut = useMutation({
    mutationFn: rejectHrClaim,
    onSuccess: () => { invalidateClaim(); onMutOk("Claim rejected."); },
    onError: onMutError,
  });

  const deptCounts = useMemo(() => {
    const counts: Record<number, number> = {};
    for (const e of employees) {
      const did = (e as { department_id?: number }).department_id;
      if (did) counts[did] = (counts[did] ?? 0) + 1;
    }
    return counts;
  }, [employees]);

  return (
    <div>
      <PageHeader title="Human Resources" />
      {msg && <Alert severity={msgType} sx={{ mb: 2 }} onClose={() => setMsg("")}>{msg}</Alert>}
      {errMsg && <Alert severity="error" sx={{ mb: 2 }} onClose={() => setErrMsg("")}>{errMsg}</Alert>}

      <SectionTabs tabs={[
        {
          id: "employees",
          label: "Employees",
          content: (
            <Stack spacing={2}>
              <Box sx={{ p: 2, border: 1, borderColor: "divider", borderRadius: 2 }}>
                <Typography fontWeight={700} sx={{ mb: 0.5 }}>
                  {editingEmpId ? "Edit Employee" : "Add Employee"}
                </Typography>
                <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
                  If a staff account already exists with the same email, it will be linked automatically.
                </Typography>
                <Stack spacing={2}>
                  <Stack direction={{ xs: "column", sm: "row" }} spacing={2}>
                    <TextField label="First name" value={empForm.first_name} onChange={(e) => setEmpForm({ ...empForm, first_name: e.target.value })} required fullWidth />
                    <TextField label="Last name" value={empForm.last_name} onChange={(e) => setEmpForm({ ...empForm, last_name: e.target.value })} required fullWidth />
                  </Stack>
                  <TextField label="Email" value={empForm.email} onChange={(e) => setEmpForm({ ...empForm, email: e.target.value })} required fullWidth />
                  <TextField label="Phone" value={empForm.phone} onChange={(e) => setEmpForm({ ...empForm, phone: e.target.value })} fullWidth />
                  <Stack direction={{ xs: "column", sm: "row" }} spacing={2}>
                    <TextField label="Job title" value={empForm.job_title} onChange={(e) => setEmpForm({ ...empForm, job_title: e.target.value })} fullWidth />
                    <TextField select label="Department" value={empForm.department_id}
                      onChange={(e) => setEmpForm({ ...empForm, department_id: e.target.value })} fullWidth>
                      <MenuItem value="">None</MenuItem>
                      {departments.map((d) => <MenuItem key={(d as { id: number }).id} value={(d as { id: number }).id}>{String(d.name)}</MenuItem>)}
                    </TextField>
                  </Stack>
                  <Stack direction={{ xs: "column", sm: "row" }} spacing={2}>
                    <TextField type="number" label="Salary" value={empForm.salary} onChange={(e) => setEmpForm({ ...empForm, salary: Number(e.target.value) })} fullWidth />
                    <TextField type="date" label="Hire date" value={empForm.hire_date} onChange={(e) => setEmpForm({ ...empForm, hire_date: e.target.value })} InputLabelProps={{ shrink: true }} fullWidth />
                  </Stack>
                  <Stack direction="row" spacing={1}>
                    <Button
                      variant="contained"
                      startIcon={<AddIcon />}
                      onClick={() => createEmp.mutate()}
                      disabled={!empForm.first_name.trim() || !empForm.last_name.trim() || !empForm.email.trim() || createEmp.isPending}
                    >
                      {editingEmpId ? "Save changes" : "Add employee"}
                    </Button>
                    {editingEmpId && (
                      <Button onClick={() => {
                        setEditingEmpId(null);
                        setEmpForm({
                          first_name: "", last_name: "", email: "", phone: "", job_title: "", salary: 0,
                          department_id: "", hire_date: todayISO(),
                        });
                      }}>
                        Cancel edit
                      </Button>
                    )}
                  </Stack>
                </Stack>
              </Box>
              <Typography fontWeight={600}>Employee list</Typography>
            <DataTable
              columns={[
                {
                  id: "name",
                  label: "Name",
                  render: (r) => `${(r as { first_name?: string }).first_name ?? ""} ${(r as { last_name?: string }).last_name ?? ""}`.trim() || "—",
                },
                { id: "email", label: "Email" },
                { id: "job_title", label: "Title" },
                {
                  id: "department_id", label: "Department",
                  render: (r) => String(deptMap[(r as { department_id?: number }).department_id ?? 0] ?? "—"),
                },
                {
                  id: "salary", label: "Salary", align: "right",
                  render: (r) => formatMoney(Number((r as { salary?: number }).salary ?? 0)),
                },
                {
                  id: "status", label: "Status",
                  render: (r) => <Chip size="small" label={String((r as { status?: string }).status ?? "")} />,
                },
                {
                  id: "staff_link", label: "Staff link",
                  render: (r) => (
                    <Typography variant="caption" color="text.secondary">
                      {(r as { user_id?: number | null }).user_id
                        ? "Linked to staff account"
                        : "No linked staff account"}
                    </Typography>
                  ),
                },
                {
                  id: "actions", label: "",
                  render: (r) => (
                    <Stack direction="row" spacing={0.5}>
                      <Button size="small" onClick={() => openEditEmp(r as Record<string, unknown>)}>Edit</Button>
                      {String((r as { status?: string }).status ?? "") === "active" && (
                        <Button
                          size="small" color="error" startIcon={<PersonOffIcon />}
                          onClick={() => termMut.mutate((r as { id: number }).id)}
                        >
                          Terminate
                        </Button>
                      )}
                    </Stack>
                  ),
                },
              ]}
              rows={employees}
              loading={empQ.isLoading}
              emptyMessage="No active employees"
              groupBy={{
                getKey: (r) => String((r as { status?: string }).status ?? "").toLowerCase() || "unknown",
              }}
            />
            </Stack>
          ),
        },
        {
          id: "contracts",
          label: "Contracts",
          content: (
            <Stack spacing={2}>
              <Card variant="outlined">
                <CardContent>
                  <Typography variant="subtitle1" gutterBottom>Add contract</Typography>
                  <Stack direction={{ xs: "column", md: "row" }} spacing={2} flexWrap="wrap">
                    <TextField select label="Employee" value={contractForm.employee_id}
                      onChange={(e) => setContractForm({ ...contractForm, employee_id: e.target.value })} sx={{ minWidth: 180 }}>
                      {empOptions.map((o) => <MenuItem key={o.id} value={o.id}>{o.label}</MenuItem>)}
                    </TextField>
                    <TextField select label="Type" value={contractForm.type}
                      onChange={(e) => setContractForm({ ...contractForm, type: e.target.value })} sx={{ minWidth: 140 }}>
                      {CONTRACT_TYPES.map((t) => <MenuItem key={t} value={t}>{t}</MenuItem>)}
                    </TextField>
                    <TextField type="date" label="Start" value={contractForm.start_date}
                      onChange={(e) => setContractForm({ ...contractForm, start_date: e.target.value })} InputLabelProps={{ shrink: true }} />
                    <TextField type="date" label="End" value={contractForm.end_date}
                      onChange={(e) => setContractForm({ ...contractForm, end_date: e.target.value })} InputLabelProps={{ shrink: true }} />
                    <TextField type="number" label="Salary" value={contractForm.salary}
                      onChange={(e) => setContractForm({ ...contractForm, salary: Number(e.target.value) })} />
                  </Stack>
                  <TextField label="Notes" value={contractForm.notes} onChange={(e) => setContractForm({ ...contractForm, notes: e.target.value })}
                    fullWidth multiline rows={2} sx={{ mt: 2 }} />
                  <Button variant="contained" sx={{ mt: 2 }} onClick={() => addContractMut.mutate()}>Save contract</Button>
                </CardContent>
              </Card>
              <DataTable
                columns={[
                  { id: "employee_name", label: "Employee" },
                  { id: "type", label: "Type" },
                  { id: "start_date", label: "Start" },
                  { id: "end_date", label: "End" },
                  { id: "salary", label: "Salary", align: "right", render: (r) => formatMoney(Number((r as { salary?: number }).salary ?? 0)) },
                  { id: "status", label: "Status" },
                  { id: "notes", label: "Notes" },
                ]}
                rows={(contractsQ.data as Record<string, unknown>[]) ?? []}
                loading={contractsQ.isLoading}
                groupBy={{
                  getKey: (r) => String((r as { status?: string }).status ?? "").toLowerCase() || "unknown",
                }}
              />
            </Stack>
          ),
        },
        {
          id: "departments",
          label: "Departments",
          content: (
            <Stack spacing={2}>
              <Stack direction="row" spacing={2}>
                <TextField label="Department name" value={deptName} onChange={(e) => setDeptName(e.target.value)} />
                <Button variant="contained" onClick={() => addDeptMut.mutate()} disabled={!deptName.trim()}>Add</Button>
              </Stack>
              <DataTable
                columns={[
                  { id: "name", label: "Department" },
                  {
                    id: "count", label: "Employees", align: "right",
                    render: (r) => String(deptCounts[(r as { id: number }).id] ?? 0),
                  },
                  {
                    id: "actions", label: "",
                    render: (r) => (
                      <Button size="small" color="error" onClick={() => delDeptMut.mutate((r as { id: number }).id)}>Delete</Button>
                    ),
                  },
                ]}
                rows={departments}
                loading={deptQ.isLoading}
              />
            </Stack>
          ),
        },
        {
          id: "attendance",
          label: "Attendance",
          content: (
            <Stack spacing={2}>
              <Card variant="outlined">
                <CardContent>
                  <Typography variant="subtitle1" gutterBottom>Log attendance</Typography>
                  <Stack direction={{ xs: "column", md: "row" }} spacing={2}>
                    <TextField select label="Employee" value={attForm.employee_id}
                      onChange={(e) => setAttForm({ ...attForm, employee_id: e.target.value })} sx={{ minWidth: 180 }}>
                      {empOptions.map((o) => <MenuItem key={o.id} value={o.id}>{o.label}</MenuItem>)}
                    </TextField>
                    <TextField type="date" label="Date" value={attForm.date}
                      onChange={(e) => setAttForm({ ...attForm, date: e.target.value })} InputLabelProps={{ shrink: true }} />
                    <TextField label="Check in" type="time" value={attForm.check_in}
                      onChange={(e) => setAttForm({ ...attForm, check_in: e.target.value })} InputLabelProps={{ shrink: true }} />
                    <TextField label="Check out" type="time" value={attForm.check_out}
                      onChange={(e) => setAttForm({ ...attForm, check_out: e.target.value })} InputLabelProps={{ shrink: true }} />
                    <TextField select label="Status" value={attForm.status}
                      onChange={(e) => setAttForm({ ...attForm, status: e.target.value })}>
                      {ATT_STATUSES.map((s) => <MenuItem key={s} value={s}>{s}</MenuItem>)}
                    </TextField>
                    <TextField label="Notes" value={attForm.notes} onChange={(e) => setAttForm({ ...attForm, notes: e.target.value })} />
                  </Stack>
                  <Button variant="contained" sx={{ mt: 2 }} onClick={() => attMut.mutate()}>Log</Button>
                </CardContent>
              </Card>
              <DataTable
                columns={[
                  { id: "employee_name", label: "Employee" },
                  { id: "date", label: "Date" },
                  { id: "status", label: "Status" },
                  { id: "hours", label: "Hours", align: "right" },
                  { id: "notes", label: "Notes" },
                ]}
                rows={(attQ.data as Record<string, unknown>[]) ?? []}
                loading={attQ.isLoading}
                groupBy={{
                  getKey: (r) => String((r as { status?: string }).status ?? "").toLowerCase() || "unknown",
                }}
              />
            </Stack>
          ),
        },
        {
          id: "leave",
          label: "Leave",
          content: (
            <Stack spacing={2}>
              <Card variant="outlined">
                <CardContent>
                  <Typography variant="subtitle1" gutterBottom>Request leave</Typography>
                  <Stack direction={{ xs: "column", md: "row" }} spacing={2} flexWrap="wrap">
                    <TextField select label="Employee" value={leaveForm.employee_id}
                      onChange={(e) => setLeaveForm({ ...leaveForm, employee_id: e.target.value })} sx={{ minWidth: 160 }}>
                      {empOptions.map((o) => <MenuItem key={o.id} value={o.id}>{o.label}</MenuItem>)}
                    </TextField>
                    <TextField select label="Leave type" value={leaveForm.leave_type_id}
                      onChange={(e) => setLeaveForm({ ...leaveForm, leave_type_id: e.target.value })} sx={{ minWidth: 160 }}>
                      {((leaveTypesQ.data as Record<string, unknown>[]) ?? []).map((lt) => (
                        <MenuItem key={(lt as { id: number }).id} value={(lt as { id: number }).id}>
                          {String((lt as { name?: string }).name ?? "")}
                        </MenuItem>
                      ))}
                    </TextField>
                    <TextField type="date" label="Start" value={leaveForm.start_date}
                      onChange={(e) => setLeaveForm({ ...leaveForm, start_date: e.target.value })} InputLabelProps={{ shrink: true }} />
                    <TextField type="date" label="End" value={leaveForm.end_date}
                      onChange={(e) => setLeaveForm({ ...leaveForm, end_date: e.target.value })} InputLabelProps={{ shrink: true }} />
                  </Stack>
                  <TextField label="Reason" value={leaveForm.reason} onChange={(e) => setLeaveForm({ ...leaveForm, reason: e.target.value })}
                    fullWidth sx={{ mt: 2 }} />
                  <Button variant="contained" sx={{ mt: 2 }} onClick={() => leaveMut.mutate()}>Submit request</Button>
                </CardContent>
              </Card>
              <DataTable
                columns={[
                  { id: "employee_name", label: "Employee" },
                  { id: "leave_type_name", label: "Type" },
                  { id: "start_date", label: "Start" },
                  { id: "end_date", label: "End" },
                  { id: "days", label: "Days", align: "right" },
                  { id: "status", label: "Status" },
                  {
                    id: "actions", label: "",
                    render: (r) => (r as { status?: string }).status === "pending" ? (
                      <Stack direction="row" spacing={1}>
                        <Button size="small" variant="contained" onClick={() => approveLeaveMut.mutate((r as { id: number }).id)}>Approve</Button>
                        <Button size="small" color="error" onClick={() => rejectLeaveMut.mutate((r as { id: number }).id)}>Reject</Button>
                      </Stack>
                    ) : null,
                  },
                ]}
                rows={(leaveQ.data as Record<string, unknown>[]) ?? []}
                loading={leaveQ.isLoading}
                groupBy={{
                  getKey: (r) => String((r as { status?: string }).status ?? "").toLowerCase() || "unknown",
                }}
              />
            </Stack>
          ),
        },
        {
          id: "payroll",
          label: "Payroll",
          content: (
            <Stack spacing={2}>
              <Stack direction="row" spacing={2} alignItems="center" flexWrap="wrap">
                <TextField type="month" label="Period" value={payrollPeriod}
                  onChange={(e) => setPayrollPeriod(e.target.value)} InputLabelProps={{ shrink: true }} />
                <Button variant="contained" onClick={() => payrollMut.mutate()} disabled={payrollMut.isPending}>
                  Run payroll + payslips
                </Button>
              </Stack>
              {((payrollQ.data as Record<string, unknown>[]) ?? []).map((run) => {
                const runId = Number(run.id);
                const open = expandedPayroll === runId;
                return (
                  <Card key={runId} variant="outlined">
                    <CardContent>
                      <Stack direction="row" justifyContent="space-between" alignItems="center" flexWrap="wrap" spacing={1}>
                        <Box>
                          <Typography fontWeight={700}>{String(run.period ?? "—")}</Typography>
                          <Typography variant="body2" color="text.secondary">
                            Status: {String(run.status ?? "draft")} · Total {formatMoney(Number(run.total ?? 0))}
                          </Typography>
                        </Box>
                        <Stack direction="row" spacing={1}>
                          <Button size="small" onClick={() => setExpandedPayroll(open ? null : runId)}>
                            {open ? "Hide payslips" : "Preview payslips"}
                          </Button>
                          {open && (
                            <Button size="small" variant="outlined" onClick={() => payslipMut.mutate()} disabled={payslipMut.isPending}>
                              Regenerate
                            </Button>
                          )}
                        </Stack>
                      </Stack>
                      {open && (
                        <Box sx={{ mt: 2 }}>
                          <DataTable
                            columns={[
                              { id: "employee_name", label: "Employee" },
                              { id: "basic_salary", label: "Basic", align: "right", render: (r) => formatMoney(Number((r as { basic_salary?: number }).basic_salary ?? 0)) },
                              { id: "allowances", label: "Allowances", align: "right", render: (r) => formatMoney(Number((r as { allowances?: number }).allowances ?? 0)) },
                              { id: "deductions", label: "Deductions", align: "right", render: (r) => formatMoney(Number((r as { deductions?: number }).deductions ?? 0)) },
                              { id: "net_pay", label: "Net pay", align: "right", render: (r) => formatMoney(Number((r as { net_pay?: number }).net_pay ?? 0)) },
                              {
                                id: "status", label: "Status",
                                render: (r) => <Chip size="small" label={String((r as { status?: string }).status ?? "draft")} />,
                              },
                            ]}
                            rows={(payslipQ.data as Record<string, unknown>[]) ?? []}
                            loading={payslipQ.isLoading}
                            emptyMessage="No payslips yet — click Regenerate"
                          />
                        </Box>
                      )}
                    </CardContent>
                  </Card>
                );
              })}
              {payrollQ.isLoading && <Typography color="text.secondary">Loading payroll runs…</Typography>}
              {!payrollQ.isLoading && !((payrollQ.data as unknown[])?.length) && (
                <Typography color="text.secondary">No payroll runs yet.</Typography>
              )}
            </Stack>
          ),
        },
        {
          id: "recruitment",
          label: "Recruitment",
          content: (
            <Stack spacing={2}>
              <Card variant="outlined">
                <CardContent>
                  <Typography variant="subtitle1" gutterBottom>New job posting</Typography>
                  <Stack spacing={2}>
                    <TextField label="Title" value={jobForm.title} onChange={(e) => setJobForm({ ...jobForm, title: e.target.value })} fullWidth />
                    <TextField label="Description" value={jobForm.description} onChange={(e) => setJobForm({ ...jobForm, description: e.target.value })} multiline rows={2} fullWidth />
                    <TextField label="Requirements" value={jobForm.requirements} onChange={(e) => setJobForm({ ...jobForm, requirements: e.target.value })} multiline rows={2} fullWidth />
                    <Button variant="contained" onClick={() => jobMut.mutate()}>Post job</Button>
                  </Stack>
                </CardContent>
              </Card>
              <DataTable
                columns={[
                  { id: "title", label: "Title" },
                  { id: "status", label: "Status" },
                  {
                    id: "actions", label: "",
                    render: (r) => (
                      <Button size="small" onClick={() => setSelectedJob((r as { id: number }).id)}>Applicants</Button>
                    ),
                  },
                ]}
                rows={(jobsQ.data as Record<string, unknown>[]) ?? []}
                loading={jobsQ.isLoading}
                groupBy={{
                  getKey: (r) => String((r as { status?: string }).status ?? "").toLowerCase() || "unknown",
                }}
              />
              {selectedJob && (
                <Box>
                  <Typography variant="subtitle2" sx={{ mb: 1 }}>Applicants</Typography>
                  <Stack direction="row" spacing={2} sx={{ mb: 2 }} flexWrap="wrap">
                    <TextField label="Name" value={applicantForm.name} onChange={(e) => setApplicantForm({ ...applicantForm, name: e.target.value })} />
                    <TextField label="Email" value={applicantForm.email} onChange={(e) => setApplicantForm({ ...applicantForm, email: e.target.value })} />
                    <Button variant="outlined" onClick={() => applicantMut.mutate()}>Add applicant</Button>
                  </Stack>
                  <DataTable
                    columns={[
                      { id: "name", label: "Name" },
                      { id: "email", label: "Email" },
                      { id: "stage", label: "Stage" },
                      {
                        id: "actions", label: "",
                        render: (r) => (
                          <TextField select size="small" value={
                            (() => {
                              const st = String((r as { stage?: string }).stage ?? "new");
                              return st === "applied" ? "new" : st;
                            })()
                          }
                            onChange={(e) => stageMut.mutate({ id: (r as { id: number }).id, stage: e.target.value })}>
                            {APPLICANT_STAGES.map((s) => <MenuItem key={s} value={s}>{s}</MenuItem>)}
                          </TextField>
                        ),
                      },
                    ]}
                    rows={(applicantsQ.data as Record<string, unknown>[]) ?? []}
                    loading={applicantsQ.isLoading}
                    groupBy={{
                      getKey: (r) => String((r as { stage?: string }).stage ?? "").toLowerCase() || "unknown",
                    }}
                  />
                </Box>
              )}
            </Stack>
          ),
        },
        {
          id: "appraisals",
          label: "Appraisals",
          content: (
            <Stack spacing={2}>
              <Card variant="outlined">
                <CardContent>
                  <Typography variant="subtitle1" gutterBottom>Record appraisal</Typography>
                  <Stack direction={{ xs: "column", md: "row" }} spacing={2} flexWrap="wrap">
                    <TextField select label="Employee" value={appraisalForm.employee_id}
                      onChange={(e) => setAppraisalForm({ ...appraisalForm, employee_id: e.target.value })} sx={{ minWidth: 160 }}>
                      {empOptions.map((o) => <MenuItem key={o.id} value={o.id}>{o.label}</MenuItem>)}
                    </TextField>
                    <TextField label="Period (e.g. 2026-Q1)" value={appraisalForm.period}
                      onChange={(e) => setAppraisalForm({ ...appraisalForm, period: e.target.value })} />
                    <TextField type="number" label="Score" value={appraisalForm.score}
                      onChange={(e) => setAppraisalForm({ ...appraisalForm, score: Number(e.target.value) })} />
                  </Stack>
                  <TextField label="Feedback" value={appraisalForm.feedback} onChange={(e) => setAppraisalForm({ ...appraisalForm, feedback: e.target.value })}
                    fullWidth multiline rows={2} sx={{ mt: 2 }} />
                  <Button variant="contained" sx={{ mt: 2 }} onClick={() => appraisalMut.mutate()}>Save appraisal</Button>
                </CardContent>
              </Card>
              <DataTable
                columns={[
                  { id: "employee_name", label: "Employee" },
                  { id: "period", label: "Period" },
                  { id: "score", label: "Score", align: "right" },
                  { id: "feedback", label: "Feedback" },
                  { id: "status", label: "Status" },
                ]}
                rows={(appraisalsQ.data as Record<string, unknown>[]) ?? []}
                loading={appraisalsQ.isLoading}
                groupBy={{
                  getKey: (r) => String((r as { status?: string }).status ?? "").toLowerCase() || "unknown",
                }}
              />
            </Stack>
          ),
        },
        {
          id: "claims",
          label: "Expense Claims",
          content: (
            <Stack spacing={2}>
              {!canApproveClaims && (
                <Alert severity="info">
                  Only managers, accountants, and admins can approve or reject expense claims.
                </Alert>
              )}
              <Card variant="outlined">
                <CardContent>
                  <Typography variant="subtitle1" gutterBottom>Submit claim</Typography>
                  <Stack direction={{ xs: "column", md: "row" }} spacing={2} flexWrap="wrap">
                    <TextField select label="Employee" value={claimForm.employee_id}
                      onChange={(e) => setClaimForm({ ...claimForm, employee_id: e.target.value })} sx={{ minWidth: 160 }}>
                      {empOptions.map((o) => <MenuItem key={o.id} value={o.id}>{o.label}</MenuItem>)}
                    </TextField>
                    <TextField label="Title" value={claimForm.title} onChange={(e) => setClaimForm({ ...claimForm, title: e.target.value })} />
                    <TextField select label="Category" value={claimForm.category}
                      onChange={(e) => setClaimForm({ ...claimForm, category: e.target.value })} sx={{ minWidth: 140 }}>
                      {CLAIM_CATEGORIES.map((c) => <MenuItem key={c} value={c}>{c}</MenuItem>)}
                    </TextField>
                    <TextField type="number" label="Amount" value={claimForm.amount}
                      onChange={(e) => setClaimForm({ ...claimForm, amount: Number(e.target.value) })} />
                    <TextField type="date" label="Date" value={claimForm.claim_date}
                      onChange={(e) => setClaimForm({ ...claimForm, claim_date: e.target.value })} InputLabelProps={{ shrink: true }} />
                    <TextField label="Receipt note" value={claimForm.receipt_note}
                      onChange={(e) => setClaimForm({ ...claimForm, receipt_note: e.target.value })} sx={{ minWidth: 180 }} />
                  </Stack>
                  <Button variant="contained" sx={{ mt: 2 }} onClick={() => claimMut.mutate()}>Submit claim</Button>
                </CardContent>
              </Card>
              <DataTable
                columns={[
                  { id: "employee_name", label: "Employee" },
                  { id: "title", label: "Title" },
                  { id: "category", label: "Category" },
                  { id: "amount", label: "Amount", align: "right", render: (r) => formatMoney(Number((r as { amount?: number }).amount ?? 0)) },
                  { id: "claim_date", label: "Date" },
                  { id: "receipt_note", label: "Receipt" },
                  { id: "status", label: "Status" },
                  {
                    id: "actions", label: "",
                    render: (r) => (r as { status?: string }).status === "draft" && canApproveClaims ? (
                      <Stack direction="row" spacing={1}>
                        <Button size="small" variant="contained" onClick={() => approveClaimMut.mutate((r as { id: number }).id)}>Approve</Button>
                        <Button size="small" color="error" onClick={() => rejectClaimMut.mutate((r as { id: number }).id)}>Reject</Button>
                      </Stack>
                    ) : null,
                  },
                ]}
                rows={(claimsQ.data as Record<string, unknown>[]) ?? []}
                loading={claimsQ.isLoading}
                groupBy={{
                  getKey: (r) => String((r as { status?: string }).status ?? "").toLowerCase() || "unknown",
                }}
              />
            </Stack>
          ),
        },
      ]} />
    </div>
  );
}
