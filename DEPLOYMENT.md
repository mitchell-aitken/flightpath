# Production Deployment Guide

This guide covers deploying your Flight Path Optimizer to various cloud platforms for public access.

## 🚀 Quick Deploy Options

### 1. Railway (Recommended - Easiest)

**Cost**: ~$5-10/month | **Setup Time**: 5 minutes

1. **Sign up** at [railway.app](https://railway.app)
2. **Connect your GitHub** repository
3. **Deploy**:
   ```bash
   # Install Railway CLI
   npm install -g @railway/cli
   
   # Login and deploy
   railway login
   railway link
   railway up
   ```
4. **Set environment variable**:
   - Go to Railway dashboard
   - Select your project → Variables
   - Add: `MAPBOX_ACCESS_TOKEN` = `your_token_here`

5. **Get your URL**: Railway will provide a public URL like `https://your-app.railway.app`

### 2. Render (Free Tier Available)

**Cost**: Free tier available | **Setup Time**: 10 minutes

1. **Sign up** at [render.com](https://render.com)
2. **Connect GitHub** and select your repository
3. **Configure**:
   - Build Command: `docker build -f Dockerfile.production -t app .`
   - Start Command: `gunicorn --bind 0.0.0.0:$PORT app:app`
4. **Environment Variables**:
   - `MAPBOX_ACCESS_TOKEN` = your token
   - `FLASK_ENV` = production

### 3. DigitalOcean App Platform

**Cost**: $5-12/month | **Setup Time**: 15 minutes

1. **Sign up** at [digitalocean.com](https://digitalocean.com)
2. **Create App** → Import from GitHub
3. **Use** the `.do/app.yaml` configuration
4. **Set secrets** in the DigitalOcean dashboard

### 4. Heroku

**Cost**: $7/month (no free tier) | **Setup Time**: 10 minutes

```bash
# Install Heroku CLI
brew install heroku/brew/heroku

# Login and create app
heroku login
heroku create your-flight-path-app

# Set environment variables
heroku config:set MAPBOX_ACCESS_TOKEN=your_token_here

# Deploy
git push heroku main
```

### 5. Google Cloud Run

**Cost**: Pay-per-use (very cheap) | **Setup Time**: 20 minutes

```bash
# Install gcloud CLI
brew install google-cloud-sdk

# Build and deploy
gcloud builds submit --tag gcr.io/PROJECT-ID/flight-path
gcloud run deploy --image gcr.io/PROJECT-ID/flight-path --platform managed
```

## 🔧 Pre-Deployment Checklist

- [ ] **Environment Variables Set**
  - `MAPBOX_ACCESS_TOKEN`
  - `FLASK_ENV=production`
  - `FLASK_DEBUG=False`

- [ ] **Repository Pushed to GitHub**
  - All files committed
  - `.env` file NOT committed (in .gitignore)

- [ ] **Domain Name** (optional)
  - Purchase domain
  - Configure DNS
  - Set up SSL/HTTPS

## 🌐 Custom Domain Setup

Most platforms support custom domains:

1. **Purchase domain** (Namecheap, GoDaddy, etc.)
2. **Add domain** in your platform's dashboard
3. **Update DNS** records:
   - CNAME: `www` → `your-app.platform.app`
   - A record: `@` → platform IP (if provided)

## 📊 Monitoring & Scaling

### Basic Monitoring
- **Health checks**: All platforms configured with `/api/config`
- **Logs**: Available in each platform's dashboard
- **Uptime**: Built-in monitoring

### Scaling Options
- **Horizontal**: Increase instance count
- **Vertical**: Upgrade instance size
- **Auto-scaling**: Available on most platforms

## 💰 Cost Comparison

| Platform | Free Tier | Paid Start | Best For |
|----------|-----------|------------|----------|
| Railway | No | $5/month | Simplicity |
| Render | Yes (limited) | $7/month | Free start |
| DigitalOcean | No | $5/month | Full control |
| Heroku | No | $7/month | Enterprise |
| Google Cloud | Yes (limited) | Pay-per-use | Scale |

## 🔒 Security Considerations

- **HTTPS**: Automatically provided by all platforms
- **Environment Variables**: Securely stored
- **Rate Limiting**: Consider adding (nginx config included)
- **Domain Validation**: Use HTTPS redirects

## 🚨 Troubleshooting

### Common Issues

1. **Build Failures**
   - Check Dockerfile syntax
   - Verify requirements.txt

2. **Environment Variables**
   - Ensure MAPBOX_ACCESS_TOKEN is set
   - Check variable names (case-sensitive)

3. **Port Issues**
   - Use `$PORT` environment variable
   - Default to 5000 if not set

4. **Memory Issues**
   - Upgrade instance size
   - Optimize Docker image

### Getting Help

- Check platform documentation
- Review application logs
- Test locally first with `./deploy.sh`

## 📈 Next Steps After Deployment

1. **Test thoroughly** with real KML files
2. **Monitor performance** and errors
3. **Set up domain** and SSL
4. **Consider CDN** for static assets
5. **Implement analytics** if needed
6. **Set up automated backups**

Your Flight Path Optimizer will be publicly accessible and ready for users worldwide! 🌍✈️ 