# Deployment Checklist for GuardAI v2

## Pre-Deployment Checks ✅

### Environment Configuration

#### Backend (.env file)
- [ ] Set `ENVIRONMENT=production`
- [ ] Configure `NEPTUNE_GRAPH_ENDPOINT` with production Neptune endpoint
- [ ] Set `AWS_REGION` to your production region
- [ ] Configure `BEDROCK_EMBEDDING_MODEL_ID` and `BEDROCK_CHAT_MODEL_ID`
- [ ] Set `S3_BUCKET_NAME` for production document storage
- [ ] Configure `REDIS_HOST` if using production Redis instance
- [ ] Update `ALLOWED_ORIGINS` to include production frontend URL(s)
- [ ] Set `DEBUG=false` for production
- [ ] Review and set appropriate `BACKEND_HOST` and `BACKEND_PORT`

#### Frontend (cirruslabs_frontend/.env.local or .env.production)
- [ ] Set `NEXT_PUBLIC_API_URL` to your production backend URL
  - Example: `NEXT_PUBLIC_API_URL=https://api.guardai.example.com`

### Code Review

#### Hardcoded URLs - ✅ FIXED
- [x] [src/lib/api.ts](cirruslabs_frontend/src/lib/api.ts) - Uses environment variable
- [x] [src/app/admin/employees/page.tsx](cirruslabs_frontend/src/app/admin/employees/page.tsx) - Now uses environment variable

#### Security
- [ ] Ensure `.env` files are in `.gitignore` (✅ Already configured)
- [ ] Remove any sensitive data or API keys from code
- [ ] Review AWS IAM policies and permissions
- [ ] Ensure SSL/TLS certificates are configured for HTTPS

#### Build & Test
- [ ] Run `npm run build` in frontend directory to check for build errors
- [ ] Run `npm run lint` to check for linting issues
- [ ] Test backend with production environment variables locally
- [ ] Test CORS settings with production URLs

### Infrastructure

#### AWS Resources
- [ ] Neptune Graph database is provisioned and accessible
- [ ] S3 bucket is created with proper encryption and policies
- [ ] IAM roles and policies are configured correctly
- [ ] Security groups allow necessary traffic
- [ ] VPC and networking are properly configured

#### Deployment Strategy
- [ ] Choose deployment method (EC2, ECS, Lambda, etc.)
- [ ] Configure load balancer if needed
- [ ] Set up auto-scaling if required
- [ ] Configure DNS and domain names
- [ ] Set up SSL/TLS certificates

### Monitoring & Logging
- [ ] Configure CloudWatch for logs and metrics
- [ ] Set up error tracking (e.g., Sentry)
- [ ] Configure application monitoring
- [ ] Set up alerts for critical errors

### Data & Backup
- [ ] Plan for database backups (Neptune snapshots)
- [ ] Configure S3 bucket versioning
- [ ] Document data recovery procedures

## Post-Deployment

- [ ] Test all critical endpoints
- [ ] Verify CORS is working correctly
- [ ] Test employee data sync
- [ ] Test document upload and retrieval
- [ ] Test chat functionality
- [ ] Test compliance checking
- [ ] Monitor error logs for first 24 hours

## Configuration Examples

### Production Backend .env
```bash
ENVIRONMENT=production
DEBUG=false
BACKEND_HOST=0.0.0.0
BACKEND_PORT=8000

# AWS Configuration
AWS_REGION=us-east-1
NEPTUNE_GRAPH_ENDPOINT=https://your-production-graph-id.neptune-graph.us-east-1.amazonaws.com
S3_BUCKET_NAME=guardai-production-documents

# Bedrock Models
BEDROCK_EMBEDDING_MODEL_ID=amazon.titan-embed-text-v2:0
BEDROCK_CHAT_MODEL_ID=anthropic.claude-3-5-sonnet-20241022-v2:0

# CORS
ALLOWED_ORIGINS=https://app.guardai.com,https://www.guardai.com

# Redis (if using production Redis)
REDIS_HOST=your-redis-endpoint.cache.amazonaws.com
REDIS_PORT=6379
```

### Production Frontend .env.production
```bash
NEXT_PUBLIC_API_URL=https://api.guardai.com
```

## Notes

- All hardcoded localhost references have been removed from the codebase
- The application uses environment variables for configuration
- `.env` files are properly excluded from version control
- Remember to rebuild the frontend after changing environment variables

## Rollback Plan

Document your rollback strategy here:
1. Keep previous deployment artifacts
2. Document database migration rollback steps
3. Have configuration backups ready
