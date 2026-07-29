import { Fragment, useMemo, useState } from "react";
import {
  Alert,
  Box,
  CircularProgress,
  Paper,
  Stack,
  Table,
  TableBody,
  TableCell,
  TableContainer,
  TableHead,
  TableRow,
  TablePagination,
  Typography,
  useMediaQuery,
  useTheme,
} from "@mui/material";
import KeyboardArrowDownIcon from "@mui/icons-material/KeyboardArrowDown";
import KeyboardArrowUpIcon from "@mui/icons-material/KeyboardArrowUp";

export interface Column<T> {
  id: string;
  label: string;
  align?: "left" | "right" | "center";
  render?: (row: T) => React.ReactNode;
}

/** Collapsible row groups (Manager Ops / Reports style). */
export type DataTableGroupBy<T> = {
  getKey: (row: T) => string;
  /** Label before "(N total records)". Defaults to the key. */
  getLabel?: (key: string, rows: T[]) => string;
  /** Preferred key order; remaining keys follow alphabetically. */
  order?: string[];
  sortKeys?: (a: string, b: string) => number;
};

interface DataTableProps<T extends { id?: number | string }> {
  columns: Column<T>[];
  rows: T[];
  loading?: boolean;
  error?: string | null;
  page?: number;
  pageSize?: number;
  total?: number;
  onPageChange?: (page: number) => void;
  onPageSizeChange?: (size: number) => void;
  emptyMessage?: string;
  /** When set, rows render under collapsible group headers. */
  groupBy?: DataTableGroupBy<T>;
}

function titleCase(s: string) {
  if (!s) return "Other";
  return s
    .replace(/[_-]+/g, " ")
    .replace(/\b\w/g, (c) => c.toUpperCase());
}

export default function DataTable<T extends { id?: number | string }>({
  columns,
  rows,
  loading,
  error,
  page = 0,
  pageSize = 25,
  total,
  onPageChange,
  onPageSizeChange,
  emptyMessage = "No records found",
  groupBy,
}: DataTableProps<T>) {
  const [collapsed, setCollapsed] = useState<Record<string, boolean>>({});
  const theme = useTheme();
  const isMobileCards = useMediaQuery(theme.breakpoints.down("sm"));

  const groups = useMemo(() => {
    if (!groupBy) return null;
    const map = new Map<string, T[]>();
    for (const row of rows) {
      const key = String(groupBy.getKey(row) || "other");
      const list = map.get(key);
      if (list) list.push(row);
      else map.set(key, [row]);
    }
    const keys = Array.from(map.keys());
    keys.sort((a, b) => {
      if (groupBy.sortKeys) return groupBy.sortKeys(a, b);
      if (groupBy.order?.length) {
        const ia = groupBy.order.indexOf(a);
        const ib = groupBy.order.indexOf(b);
        const ra = ia === -1 ? 999 : ia;
        const rb = ib === -1 ? 999 : ib;
        if (ra !== rb) return ra - rb;
      }
      return a.localeCompare(b);
    });
    return keys.map((key) => {
      const groupRows = map.get(key) ?? [];
      return {
        key,
        label: groupBy.getLabel?.(key, groupRows) ?? titleCase(key),
        rows: groupRows,
      };
    });
  }, [rows, groupBy]);

  const toggle = (key: string) => {
    setCollapsed((prev) => ({ ...prev, [key]: !prev[key] }));
  };

  if (loading) {
    return (
      <Box sx={{ display: "flex", justifyContent: "center", py: 6 }}>
        <CircularProgress />
      </Box>
    );
  }
  if (error) {
    return <Alert severity="error">{error}</Alert>;
  }

  const count = total ?? rows.length;

  const renderCardRow = (row: T, idx: number, keyPrefix = "") => {
    const rowKey = `${keyPrefix}${row.id ?? idx}`;
    return (
      <Paper key={rowKey} variant="outlined" sx={{ p: 1, borderRadius: 1 }}>
        <Stack spacing={0.5}>
          {columns.map((col) => {
            const rawValue = col.render
              ? col.render(row)
              : String((row as Record<string, unknown>)[col.id] ?? "");

            const showLabel = Boolean(col.label);
            return (
              <Box key={col.id}>
                {showLabel && (
                  <Typography
                    variant="caption"
                    color="text.secondary"
                    sx={{ display: "block", fontSize: 11, lineHeight: 1.2 }}
                  >
                    {col.label}
                  </Typography>
                )}
                <Box sx={{ textAlign: col.align || "left" }}>
                  {rawValue || rawValue === 0 ? rawValue : "—"}
                </Box>
              </Box>
            );
          })}
        </Stack>
      </Paper>
    );
  };

  const renderRow = (row: T, idx: number, keyPrefix = "") => (
    <TableRow key={`${keyPrefix}${row.id ?? idx}`} hover>
      {columns.map((col) => (
        <TableCell key={col.id} align={col.align || "left"} sx={{ fontSize: 12 }}>
          {col.render ? col.render(row) : String((row as Record<string, unknown>)[col.id] ?? "")}
        </TableCell>
      ))}
    </TableRow>
  );

  if (isMobileCards) {
    return (
      <Paper variant="outlined">
        <Box sx={{ p: 1 }}>
          {rows.length === 0 ? (
            <Box sx={{ py: 3, textAlign: "center" }}>
              <Typography sx={{ color: "text.secondary" }}>{emptyMessage}</Typography>
            </Box>
          ) : groups ? (
            <Stack spacing={1}>
              {groups.map((group) => {
                const isCollapsed = !!collapsed[group.key];
                const Icon = isCollapsed ? KeyboardArrowDownIcon : KeyboardArrowUpIcon;
                return (
                  <Box key={group.key}>
                    <Box
                      onClick={() => toggle(group.key)}
                      sx={{
                        bgcolor: "action.hover",
                        cursor: "pointer",
                        borderRadius: 1,
                        px: 1,
                        py: 0.75,
                        "&:hover": { bgcolor: "action.selected" },
                        userSelect: "none",
                      }}
                    >
                      <Stack direction="row" alignItems="center" spacing={1}>
                        <Icon fontSize="small" sx={{ color: "text.secondary" }} />
                        <Typography variant="subtitle2" fontWeight={700} sx={{ flex: 1, fontSize: 13 }}>
                          {group.label} ({group.rows.length} total records)
                        </Typography>
                      </Stack>
                    </Box>

                    {!isCollapsed && (
                      <Stack spacing={1} sx={{ mt: 1 }}>
                        {group.rows.map((row, idx) => renderCardRow(row, idx, `${group.key}-`))}
                      </Stack>
                    )}
                  </Box>
                );
              })}
            </Stack>
          ) : (
            <Stack spacing={1}>
              {rows.map((row, idx) => renderCardRow(row, idx))}
            </Stack>
          )}
        </Box>

        {onPageChange && (
          <TablePagination
            component="div"
            count={count}
            page={page}
            onPageChange={(_, p) => onPageChange(p)}
            rowsPerPage={pageSize}
            onRowsPerPageChange={(e) => {
              onPageSizeChange?.(parseInt(e.target.value, 10));
              onPageChange?.(0);
            }}
            rowsPerPageOptions={["10", "25", "50"].map((x) => Number(x))}
          />
        )}
      </Paper>
    );
  }

  return (
    <Paper variant="outlined">
      <TableContainer>
        <Table size="small">
          <TableHead>
            <TableRow>
              {columns.map((col) => (
                <TableCell key={col.id} align={col.align || "left"} sx={{ fontWeight: 700, fontSize: 12 }}>
                  {col.label}
                </TableCell>
              ))}
            </TableRow>
          </TableHead>
          <TableBody>
            {rows.length === 0 ? (
              <TableRow>
                <TableCell colSpan={columns.length} align="center" sx={{ py: 4, color: "text.secondary" }}>
                  {emptyMessage}
                </TableCell>
              </TableRow>
            ) : groups ? (
              groups.map((group) => {
                const isCollapsed = !!collapsed[group.key];
                const Icon = isCollapsed ? KeyboardArrowDownIcon : KeyboardArrowUpIcon;
                return (
                  <Fragment key={group.key}>
                    <TableRow
                      onClick={() => toggle(group.key)}
                      sx={{
                        bgcolor: "action.hover",
                        cursor: "pointer",
                        "&:hover": { bgcolor: "action.selected" },
                        userSelect: "none",
                      }}
                    >
                      <TableCell colSpan={columns.length} sx={{ py: 1 }}>
                        <Stack direction="row" alignItems="center" spacing={1}>
                          <Icon fontSize="small" sx={{ color: "text.secondary" }} />
                          <Typography variant="subtitle2" fontWeight={700} sx={{ flex: 1, fontSize: 13 }}>
                            {group.label} ({group.rows.length} total records)
                          </Typography>
                        </Stack>
                      </TableCell>
                    </TableRow>
                    {!isCollapsed && group.rows.map((row, idx) => renderRow(row, idx, `${group.key}-`))}
                  </Fragment>
                );
              })
            ) : (
              rows.map((row, idx) => renderRow(row, idx))
            )}
          </TableBody>
        </Table>
      </TableContainer>
      {onPageChange && (
        <TablePagination
          component="div"
          count={count}
          page={page}
          onPageChange={(_, p) => onPageChange(p)}
          rowsPerPage={pageSize}
          onRowsPerPageChange={(e) => {
            onPageSizeChange?.(parseInt(e.target.value, 10));
            onPageChange?.(0);
          }}
          rowsPerPageOptions={[10, 25, 50]}
        />
      )}
    </Paper>
  );
}

/** Group key from an ISO date string (YYYY-MM-DD). */
export function dayGroupKey(iso?: string | null): string {
  if (!iso) return "unknown";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return String(iso).slice(0, 10) || "unknown";
  return d.toISOString().slice(0, 10);
}
