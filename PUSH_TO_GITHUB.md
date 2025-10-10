# Push to GitHub - Quick Guide

## Prerequisites

Make sure you have:
- ✅ Git installed
- ✅ GitHub CLI installed (optional but recommended)
- ✅ GitHub account (@rolveb)

## Option 1: Using GitHub CLI (Recommended)

### Step 1: Navigate to Directory
```powershell
cd C:\work\textual-image-web
```

### Step 2: Initialize Git
```powershell
git init
git add .
git commit -m "Initial commit: textual-image-web project

- MIT License with LGPL-3.0 dependency notice
- Complete legal compliance documentation  
- Modern Python packaging (Python 3.8-3.13)
- GitHub Actions CI/CD with uv
- Comprehensive documentation and blog post"
```

### Step 3: Authenticate with GitHub (if needed)
```powershell
gh auth login
# Follow the prompts to authenticate
```

### Step 4: Create Repository and Push
```powershell
# Create public repository
gh repo create textual-image-web --public --source=. --remote=origin --description="Web-based image rendering support for Textual applications"

# Push to GitHub
git push -u origin main
```

## Option 2: Using GitHub Website

### Step 1: Create Repository on GitHub
1. Go to https://github.com/new
2. Repository name: `textual-image-web`
3. Description: "Web-based image rendering support for Textual applications"
4. Visibility: **Public**
5. **DO NOT** initialize with README, .gitignore, or license (we have them)
6. Click "Create repository"

### Step 2: Initialize and Push
```powershell
cd C:\work\textual-image-web

git init
git add .
git commit -m "Initial commit: textual-image-web project

- MIT License with LGPL-3.0 dependency notice
- Complete legal compliance documentation
- Modern Python packaging (Python 3.8-3.13)
- GitHub Actions CI/CD with uv
- Comprehensive documentation and blog post"

# Add your GitHub repo as remote (replace rolveb with your username if different)
git remote add origin https://github.com/rolveb/textual-image-web.git

# Push to GitHub
git branch -M main
git push -u origin main
```

## After Pushing

### 1. Verify Repository
Visit: https://github.com/rolveb/textual-image-web

### 2. Enable Discussions (Optional)
- Go to Settings > General > Features
- Check "Discussions"

### 3. Add Topics
- On your repository page, click the gear icon next to "About"
- Add topics: `textual`, `tui`, `python`, `image-rendering`, `web`, `terminal`

### 4. Set Up Codecov (Optional)
1. Sign up at https://codecov.io
2. Connect your GitHub account
3. Enable coverage for textual-image-web

### 5. Check CI/CD
- Go to the "Actions" tab
- Your first workflow should run automatically
- Verify tests pass on all platforms

## Troubleshooting

### "gh: command not found"
Install GitHub CLI:
```powershell
winget install GitHub.cli
```

### Authentication Issues
```powershell
# Check current authentication
gh auth status

# Re-authenticate if needed
gh auth login
```

### Git Not Found
Install Git:
```powershell
winget install Git.Git
```

### Permission Denied
Make sure you're authenticated and have the correct permissions:
```powershell
gh auth status
```

## Next Steps After Pushing

1. **Share the blog post**: The Quarto document in `docs/blog-post.qmd` is ready
2. **Add your code**: Place implementation in `src/textual_image_web/`
3. **Write examples**: Add demos to `examples/`
4. **Create tests**: Build test suite in `tests/`
5. **Watch CI/CD**: Monitor the Actions tab for build status

## Useful Commands

```powershell
# View repository info
gh repo view rolveb/textual-image-web

# Open repository in browser
gh repo view rolveb/textual-image-web --web

# Create first issue
gh issue create --title "Add source code implementation" --body "Move textual-image-web implementation to src/"

# View repository stats
gh repo view rolveb/textual-image-web --json name,description,createdAt,stargazersCount
```

---

**Ready?** Run the commands above to push your repository to GitHub! 🚀