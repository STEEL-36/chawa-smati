import { useRef, useState } from "react";
import { Alert, Button, LinearProgress, Stack } from "@mui/material";
import CloudUploadIcon from "@mui/icons-material/CloudUpload";
import { uploadFile, UploadSession } from "@/services/uploads";
import { apiErrorMessage } from "@/utils/format";

interface FileUploadProps {
  category?: string;
  label?: string;
  accept?: string;
  onComplete?: (result: UploadSession) => void;
}

export default function FileUpload({
  category = "document",
  label = "Upload file",
  accept,
  onComplete,
}: FileUploadProps) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [done, setDone] = useState("");

  const handleFile = async (file: File | null) => {
    if (!file) return;
    setBusy(true);
    setError("");
    setDone("");
    try {
      const result = await uploadFile(file, category);
      if (onComplete) {
        await onComplete(result);
      }
      const msg = result.file_name || result.public_url || "ok";
      setDone(`Uploaded: ${msg}`);
    } catch (e) {
      setError(apiErrorMessage(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Stack spacing={1}>
      <input
        ref={inputRef}
        type="file"
        accept={accept}
        hidden
        onChange={(e) => handleFile(e.target.files?.[0] ?? null)}
      />
      <Button
        variant="outlined"
        startIcon={<CloudUploadIcon />}
        disabled={busy}
        onClick={() => inputRef.current?.click()}
      >
        {label}
      </Button>
      {busy && <LinearProgress />}
      {error && <Alert severity="error">{error}</Alert>}
      {done && <Alert severity="success">{done}</Alert>}
    </Stack>
  );
}
