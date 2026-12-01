# G2P Coreceptor Submission Server

A FastAPI + Playwright app that:
- Batch submits sequences to <b>Geno2Pheno Coreceptor</b> with significance level set to 15%
- Handles G2P limit of 50 sequences per submission and unique display for single sequence submissions
- <b>Inputs</b> limited to .fasta, .fa, .txt
- Queues and processes submissions one at a time to not stress out external server
- Returns compressed <b>results</b> via email
- Deployable to OpenShift with a working Python Playwright setup

## Example Usage

```bash
curl -X POST http://localhost:8080/submit \
  -F "job_id=submission_1" \
  -F "email=user@uni.edu" \
  -F "archive_format=zip" \
  -F "files=@./test.fasta"
  -F "files=@./another_file.fasta"
```

### UI for submissions available at <a href="https://primer-id.org/coreceptor" style="text-decoration: underline;">Primer ID website</a>