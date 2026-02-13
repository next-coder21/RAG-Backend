# 🔍 Google Search API Setup Guide

## Overview

This guide will help you set up Google Custom Search API for the Hybrid mode to perform real-time web searches.

---

## 📋 Prerequisites

- Google Account
- 5-10 minutes of setup time

---

## 🚀 Step-by-Step Setup

### Step 1: Get Google API Key

1. **Go to Google Cloud Console**
   - Visit: https://console.cloud.google.com/

2. **Create a New Project** (or select existing)
   - Click "Select a project" → "New Project"
   - Name: "HTI-RAG-Search" (or any name)
   - Click "Create"

3. **Enable Custom Search API**
   - Go to: https://console.cloud.google.com/apis/library
   - Search for "Custom Search API"
   - Click on it → Click "Enable"

4. **Create API Key**
   - Go to: https://console.cloud.google.com/apis/credentials
   - Click "Create Credentials" → "API Key"
   - Copy the API key (looks like: `AIzaSyXXXXXXXXXXXXXXXXXXXXXXXXXXXXXX`)
   - **Save this key!**

---

### Step 2: Create Custom Search Engine

1. **Go to Programmable Search Engine**
   - Visit: https://programmablesearchengine.google.com/

2. **Create New Search Engine**
   - Click "Add" or "Create"
   - **Search engine name**: "HTI RAG Search"
   - **What to search**: Select "Search the entire web"
   - Click "Create"

3. **Get Search Engine ID**
   - After creation, click on your search engine
   - Click "Setup" or "Control Panel"
   - Find "Search engine ID" (looks like: `a1b2c3d4e5f6g7h8i`)
   - **Copy this ID!**

---

### Step 3: Configure Environment Variables

#### Option A: Using .env File (Recommended)

1. **Create/Edit `.env` file** in `Backend/` directory:

```bash
# Google Search API Configuration
GOOGLE_API_KEY=AIzaSyXXXXXXXXXXXXXXXXXXXXXXXXXXXXXX
GOOGLE_CSE_ID=a1b2c3d4e5f6g7h8i
```

2. **Save the file**

#### Option B: System Environment Variables (Windows)

1. **Open Environment Variables**
   - Press `Win + R`
   - Type `sysdm.cpl` → Enter
   - Go to "Advanced" tab → "Environment Variables"

2. **Add New Variables**
   - Click "New" under "User variables"
   - Variable name: `GOOGLE_API_KEY`
   - Variable value: Your API key
   - Click OK
   - Repeat for `GOOGLE_CSE_ID`

3. **Restart Terminal/IDE**

---

### Step 4: Install Required Package

```bash
cd Backend
pip install google-api-python-client
```

Or install from requirements:
```bash
pip install -r requirements.txt
```

---

### Step 5: Restart Backend

```bash
python app.py
```

**Look for this message:**
```
✅ Google Search API initialized
```

If you see:
```
⚠️ Warning: Google Search API credentials not configured
```
Then check your environment variables.

---

## 🧪 Testing

### Test 1: Check API Availability

In Python console:
```python
from src.utils.google_search import google_search

# Check if available
print(google_search.is_available())  # Should print: True

# Test search
results = google_search.search("Python programming", num_results=3)
print(results)
```

### Test 2: Use Hybrid Mode

1. **Open your chat application**
2. **Select "Hybrid" mode**
3. **Ask a question** that's not in your documents:
   ```
   What are the latest trends in AI for 2026?
   ```
4. **Check backend logs** for:
   ```
   📡 Hybrid Mode: Documents insufficient, performing web search...
   🔍 Google Search: Found 5 results for 'latest trends in AI for 2026'
   ✅ Added 5 web search results to context
   ```

---

## 💰 Pricing & Limits

### Free Tier
- **100 queries per day** - FREE
- **10,000 queries per day** - $5/1000 queries

### For This Project
- Typical usage: 10-50 queries/day
- **Cost**: FREE (within free tier)

### Monitor Usage
- Go to: https://console.cloud.google.com/apis/dashboard
- Check "Custom Search API" usage

---

## 🔒 Security Best Practices

### 1. Restrict API Key

In Google Cloud Console:
1. Go to Credentials
2. Click on your API key
3. Under "API restrictions":
   - Select "Restrict key"
   - Choose "Custom Search API"
4. Under "Application restrictions":
   - Select "IP addresses"
   - Add your server IP
5. Save

### 2. Never Commit .env File

Add to `.gitignore`:
```
.env
*.env
```

### 3. Rotate Keys Regularly

- Change API keys every 3-6 months
- Revoke old keys after rotation

---

## 🐛 Troubleshooting

### Issue 1: "API key not valid"

**Solution:**
- Check if Custom Search API is enabled
- Verify API key is correct (no extra spaces)
- Wait 1-2 minutes after creating key

### Issue 2: "Search engine ID not found"

**Solution:**
- Verify CSE ID is correct
- Make sure search engine is set to "Search the entire web"

### Issue 3: "Quota exceeded"

**Solution:**
- You've hit the 100/day limit
- Wait 24 hours or upgrade to paid tier
- Check usage at: https://console.cloud.google.com/apis/dashboard

### Issue 4: "Module not found: googleapiclient"

**Solution:**
```bash
pip install google-api-python-client
```

---

## 📊 How It Works

```
User Query in Hybrid Mode
         ↓
Search Internal Documents
         ↓
    ┌─────────────────────┐
    │ Enough Documents?   │
    ├─────────────────────┤
    │ YES → Use docs only │
    │ NO  → Add web search│
    └─────────────────────┘
         ↓
   Google Search API
         ↓
   Get Top 5 Results
         ↓
   Format as Context
         ↓
   Combine with Docs
         ↓
   Generate Response
```

---

## 📝 Example Response

**Query:** "What are the latest AI trends?"

**Backend Logs:**
```
🔎 [Client: abc123] Searching: What are the latest AI trends?
📡 Hybrid Mode: Documents insufficient, performing web search...
🔍 Google Search: Found 5 results for 'What are the latest AI trends?'
✅ Added 5 web search results to context
🤖 AI Mode: hybrid
```

**Response:**
```markdown
### 🤖 Latest AI Trends in 2026

#### From Web Search Results

Based on recent developments:

1. **Multimodal AI Models**
   - GPT-5 and Claude 4 now process text, images, video, and audio
   - Source: TechCrunch

2. **AI Agents**
   - Autonomous AI agents handling complex workflows
   - 67% adoption in Fortune 500
   - Source: Forbes

3. **Edge AI**
   - AI running on devices without cloud
   - 3x faster, more private
   - Source: MIT Technology Review

...
```

---

## ✅ Verification Checklist

- [ ] Google Cloud project created
- [ ] Custom Search API enabled
- [ ] API key obtained
- [ ] Custom Search Engine created
- [ ] CSE ID obtained
- [ ] Environment variables set
- [ ] Package installed
- [ ] Backend restarted
- [ ] "✅ Google Search API initialized" message seen
- [ ] Test search successful
- [ ] Hybrid mode working

---

## 🔗 Useful Links

- **Google Cloud Console**: https://console.cloud.google.com/
- **Custom Search Engine**: https://programmablesearchengine.google.com/
- **API Documentation**: https://developers.google.com/custom-search/v1/overview
- **Pricing**: https://developers.google.com/custom-search/v1/overview#pricing

---

## 💡 Tips

1. **Test with simple queries first** (e.g., "Python programming")
2. **Monitor your quota** to avoid hitting limits
3. **Use Hybrid mode selectively** - not all queries need web search
4. **Check backend logs** to see when web search is triggered

---

*Setup Time: ~10 minutes*
*Cost: FREE (100 queries/day)*
*Difficulty: Easy*
