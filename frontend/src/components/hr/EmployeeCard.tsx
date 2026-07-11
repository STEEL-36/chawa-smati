import { Box, Button, Card, CardContent, Chip, Stack, Typography } from "@mui/material";
import PersonOffIcon from "@mui/icons-material/PersonOff";
import { formatMoney } from "@/utils/format";

interface EmployeeCardProps {
  employee: Record<string, unknown>;
  departmentName: string;
  onTerminate: (id: number) => void;
}

export default function EmployeeCard({ employee, departmentName, onTerminate }: EmployeeCardProps) {
  const id = Number(employee.id);
  const status = String(employee.status ?? "active");
  const linked = !!employee.user_id;

  return (
    <Card variant="outlined">
      <CardContent sx={{ py: 1.5, "&:last-child": { pb: 1.5 } }}>
        <Stack direction={{ xs: "column", md: "row" }} spacing={2} alignItems={{ md: "center" }}>
          <Box sx={{ flex: 3 }}>
            <Typography fontWeight={600}>
              {String(employee.first_name ?? "")} {String(employee.last_name ?? "")}
            </Typography>
            <Typography variant="body2" color="text.secondary">{String(employee.email ?? "")}</Typography>
            <Typography variant="caption" sx={{ color: linked ? "primary.main" : "warning.main" }}>
              {linked ? "Linked to staff account" : "No linked staff account"}
            </Typography>
          </Box>
          <Typography variant="body2" sx={{ flex: 2 }}>{String(employee.job_title || "—")}</Typography>
          <Typography variant="body2" color="text.secondary" sx={{ flex: 2 }}>{departmentName}</Typography>
          <Typography variant="body2" sx={{ flex: 2, color: "success.main", fontWeight: 600 }}>
            {formatMoney(Number(employee.salary ?? 0))}
          </Typography>
          <Box sx={{ flex: 1 }}>
            <Chip size="small" label={status} color={status === "active" ? "success" : "default"} />
          </Box>
          <Box sx={{ flex: 1 }}>
            {status === "active" && (
              <Button size="small" color="error" startIcon={<PersonOffIcon />} onClick={() => onTerminate(id)}>
                Terminate
              </Button>
            )}
          </Box>
        </Stack>
      </CardContent>
    </Card>
  );
}
