#!/bin/bash

echo "🚀 Flight Path Optimizer - Production Deployment Helper"
echo "======================================================"

# Check if git is initialized
if [ ! -d ".git" ]; then
    echo "❌ Git repository not found. Initializing..."
    git init
    echo "✅ Git repository initialized"
fi

# Check if .env exists
if [ ! -f ".env" ]; then
    echo "❌ .env file not found. Creating from template..."
    cp .env.example .env
    echo "⚠️  Please edit .env and add your MAPBOX_ACCESS_TOKEN"
    echo "   You can get one at: https://account.mapbox.com/access-tokens/"
    exit 1
fi

# Check if MAPBOX_ACCESS_TOKEN is set
if ! grep -q "^MAPBOX_ACCESS_TOKEN=pk\." .env; then
    echo "⚠️  MAPBOX_ACCESS_TOKEN not properly set in .env file"
    echo "   Please edit .env and add your token"
    exit 1
fi

echo "✅ Environment configuration looks good"

# Check if files are staged for commit
if [ -z "$(git status --porcelain)" ]; then
    echo "✅ No changes to commit"
else
    echo "📝 Staging files for commit..."
    git add .
    
    echo "💬 Enter commit message (or press Enter for default):"
    read -r commit_message
    if [ -z "$commit_message" ]; then
        commit_message="Ready for production deployment"
    fi
    
    git commit -m "$commit_message"
    echo "✅ Changes committed"
fi

# Check if remote origin exists
if ! git remote get-url origin > /dev/null 2>&1; then
    echo "⚠️  No GitHub remote found. Please:"
    echo "   1. Create a repository on GitHub"
    echo "   2. Run: git remote add origin https://github.com/yourusername/yourrepo.git"
    echo "   3. Run this script again"
    exit 1
fi

echo "🔄 Pushing to GitHub..."
git push origin main

echo ""
echo "🎉 Your code is ready for production deployment!"
echo ""
echo "🚀 Quick Deploy Options:"
echo ""
echo "1️⃣  Railway (Recommended - 5 minutes):"
echo "   • Visit: https://railway.app"
echo "   • Connect GitHub → Select this repository"
echo "   • Add environment variable: MAPBOX_ACCESS_TOKEN"
echo "   • Deploy automatically!"
echo ""
echo "2️⃣  Render (Free tier available):"
echo "   • Visit: https://render.com"
echo "   • New → Web Service → Connect GitHub"
echo "   • Select Docker environment"
echo "   • Add MAPBOX_ACCESS_TOKEN in environment variables"
echo ""
echo "3️⃣  DigitalOcean App Platform:"
echo "   • Visit: https://cloud.digitalocean.com/apps"
echo "   • Create App → GitHub → Select repository"
echo "   • Uses .do/app.yaml configuration automatically"
echo ""
echo "📖 For detailed instructions, see: DEPLOYMENT.md"
echo ""
echo "🌍 After deployment, your app will be publicly accessible!"
echo "   Anyone can use it without installing anything." 