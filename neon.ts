import { defineConfig } from "@neon/config/v1";

export default defineConfig({
  preview: {
    buckets: {
      // Bifogade filer. `public_read` because that is what the Supabase bucket
      // was: the mirrored URL is stored in proposals.files and served to
      // visitors as-is, and a presigned URL would expire in the row.
      //
      // Declared here so `neon deploy` provisions it on every branch — the
      // point of ADR 0007's move is that objects branch with the database, so
      // a branched proposal row's storage_url still resolves.
      //
      // The name is hyphenated, not the Supabase bucket's `proposal_files`:
      // Neon bucket names follow S3/DNS rules.
      "proposal-files": { access: "public_read" },
    },
  },
});
