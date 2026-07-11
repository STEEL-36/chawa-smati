import { api } from "./api";

export async function fetchEmployees(status = "active") {
  const { data } = await api.get("/hr/employees", { params: { status } });
  return data;
}

export async function fetchDepartments() {
  const { data } = await api.get("/hr/departments");
  return data;
}

export async function fetchLeaveRequests(params?: { employee_id?: number; status?: string }) {
  const { data } = await api.get("/hr/leave-requests", { params });
  return data;
}

export async function fetchLeaveTypes() {
  const { data } = await api.get("/hr/leave-types");
  return data;
}

export async function fetchContracts() {
  const { data } = await api.get("/hr/contracts");
  return data;
}

export async function fetchAttendance(params?: { employee_id?: number; month?: string }) {
  const { data } = await api.get("/hr/attendance", { params });
  return data;
}

export async function fetchPayrollRuns() {
  const { data } = await api.get("/hr/payroll-runs");
  return data;
}

export async function fetchPayslips(payrollId: number) {
  const { data } = await api.get(`/hr/payroll-runs/${payrollId}/payslips`);
  return data;
}

export async function fetchJobPostings(status?: string) {
  const { data } = await api.get("/hr/job-postings", { params: { status } });
  return data;
}

export async function fetchApplicants(jobId: number) {
  const { data } = await api.get(`/hr/job-postings/${jobId}/applicants`);
  return data;
}

export async function fetchAppraisals(employeeId?: number) {
  const { data } = await api.get("/hr/appraisals", { params: { employee_id: employeeId } });
  return data;
}

export async function fetchHrClaims(params?: { employee_id?: number; status?: string }) {
  const { data } = await api.get("/hr/claims", { params });
  return data;
}

export async function addEmployee(payload: Record<string, unknown>) {
  const { data } = await api.post("/hr/employees", payload);
  return data;
}

export async function updateEmployee(id: number, payload: Record<string, unknown>) {
  const { data } = await api.patch(`/hr/employees/${id}`, payload);
  return data;
}

export async function terminateEmployee(id: number) {
  const { data } = await api.post(`/hr/employees/${id}/terminate`);
  return data;
}

export async function addDepartment(name: string) {
  const { data } = await api.post("/hr/departments", { name });
  return data;
}

export async function deleteDepartment(id: number) {
  const { data } = await api.delete(`/hr/departments/${id}`);
  return data;
}

export async function addContract(payload: Record<string, unknown>) {
  const { data } = await api.post("/hr/contracts", payload);
  return data;
}

export async function logAttendance(payload: Record<string, unknown>) {
  const { data } = await api.post("/hr/attendance", payload);
  return data;
}

export async function requestLeave(payload: Record<string, unknown>) {
  const { data } = await api.post("/hr/leave-requests", payload);
  return data;
}

export async function approveLeave(id: number) {
  const { data } = await api.post(`/hr/leave-requests/${id}/approve`);
  return data;
}

export async function rejectLeave(id: number) {
  const { data } = await api.post(`/hr/leave-requests/${id}/reject`);
  return data;
}

export async function createPayroll(period: string, generateSlips = true) {
  const { data } = await api.post("/hr/payroll-runs", { period }, { params: { generate_slips: generateSlips } });
  return data;
}

export async function generatePayslips(payrollId: number) {
  const { data } = await api.post(`/hr/payroll-runs/${payrollId}/payslips`);
  return data;
}

export async function addJobPosting(payload: Record<string, unknown>) {
  const { data } = await api.post("/hr/job-postings", payload);
  return data;
}

export async function addApplicant(jobId: number, payload: Record<string, unknown>) {
  const { data } = await api.post(`/hr/job-postings/${jobId}/applicants`, payload);
  return data;
}

export async function updateApplicantStage(applicantId: number, stage: string) {
  const { data } = await api.patch(`/hr/applicants/${applicantId}/stage`, { stage });
  return data;
}

export async function addAppraisal(payload: Record<string, unknown>) {
  const { data } = await api.post("/hr/appraisals", payload);
  return data;
}

export async function submitHrClaim(payload: Record<string, unknown>) {
  const { data } = await api.post("/hr/claims", payload);
  return data;
}

export async function approveHrClaim(id: number) {
  const { data } = await api.post(`/hr/claims/${id}/approve`);
  return data;
}

export async function rejectHrClaim(id: number) {
  const { data } = await api.post(`/hr/claims/${id}/reject`);
  return data;
}
