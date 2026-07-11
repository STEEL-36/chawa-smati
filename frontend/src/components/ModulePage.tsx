import { ReactNode } from "react";
import { Box, Card, CardContent, CircularProgress, Typography } from "@mui/material";
import { useQuery } from "@tanstack/react-query";
import { api } from "@/services/api";

interface ModulePageProps {
  title: string;
  endpoint: string;
  description?: string;
  children?: ReactNode;
}

export default function ModulePage({ title, endpoint, description, children }: ModulePageProps) {
  const { data, isLoading, error } = useQuery({
    queryKey: [endpoint],
    queryFn: async () => {
      const { data: res } = await api.get(endpoint);
      return res;
    },
  });

  return (
    <Box>
      <Typography variant="h4" gutterBottom>{title}</Typography>
      {description && (
        <Typography color="text.secondary" sx={{ mb: 2 }}>{description}</Typography>
      )}
      {children}
      <Card>
        <CardContent>
          {isLoading && <CircularProgress size={28} />}
          {error && (
            <Typography color="error">
              {(error as Error).message || "Failed to load data"}
            </Typography>
          )}
          {!isLoading && !error && (
            <Box component="pre" sx={{ overflow: "auto", fontSize: 12, m: 0 }}>
              {JSON.stringify(data, null, 2)}
            </Box>
          )}
        </CardContent>
      </Card>
    </Box>
  );
}
