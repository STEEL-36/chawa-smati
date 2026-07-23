import { Component, type ErrorInfo, type ReactNode } from "react";
import { Alert, Box, Button, Typography } from "@mui/material";

interface Props {
  children: ReactNode;
}

interface State {
  error: Error | null;
}

export default class PlatformErrorBoundary extends Component<Props, State> {
  state: State = { error: null };

  static getDerivedStateFromError(error: Error): State {
    return { error };
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    console.error("Platform page error:", error, info);
  }

  render() {
    if (this.state.error) {
      return (
        <Box sx={{ py: 2 }}>
          <Alert severity="error" sx={{ mb: 2 }}>
            This page failed to render: {this.state.error.message}
          </Alert>
          <Button variant="outlined" onClick={() => this.setState({ error: null })}>
            Try again
          </Button>
          <Typography variant="caption" display="block" sx={{ mt: 1 }} color="text.secondary">
            If the problem persists, refresh the browser or contact support.
          </Typography>
        </Box>
      );
    }
    return this.props.children;
  }
}
