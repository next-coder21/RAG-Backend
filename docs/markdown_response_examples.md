# Sample Markdown Response Formats

This document shows examples of how the AI backend will format responses using markdown.

---

## Example 1: Holiday List

### 🎉 Hephzibah Technologies India Pvt Ltd - Holiday Calendar 2026

#### 📅 Public Holidays

| Date | Day | Holiday Name |
|------|-----|--------------|
| **1 Jan 2026** | Thursday | 🎊 New Year's Day |
| **14 Jan 2026** | Wednesday | 🌾 Pongal |
| **26 Jan 2026** | Monday | 🇮🇳 Republic Day |
| **3 Apr 2026** | Friday | ✝️ Good Friday |
| **1 May 2026** | Friday | 👷 May Day |
| **15 Aug 2026** | Saturday | 🇮🇳 Independence Day |
| **14 Sep 2026** | Monday | 🐘 Ganesh Chaturthi |
| **2 Oct 2026** | Friday | 🕊️ Gandhi Jayanthi |
| **20 Oct 2026** | Tuesday | 🗡️ Ayutha Pooja / Vijaya Dashmi |
| **8 Nov 2026** | Sunday | 🪔 Deepavali |
| **25 Dec 2026** | Friday | 🎄 Christmas Day |

#### 🌟 Restricted Holidays

| Date | Day | Holiday Name |
|------|-----|--------------|
| **14 Apr 2026** | Tuesday | 🌸 Tamil New Year |
| **26 Jun 2026** | Friday | 🌙 Muharram |
| **26 Aug 2026** | Wednesday | 🕌 Miladi-Nabi |

#### 💼 Leave Policy

✅ **All 24 leaves are paid holidays**, including:
- **CL** (Casual Leave)
- **EL** (Earned Leave)  
- **SL** (Sick Leave)
- **Saturdays & Sundays**
- **Restricted Holidays**
- **Public Holidays**

> **Note:** Employees can avail Restricted Holidays based on personal preference. Please plan leaves in advance and coordinate with your team.

---

## Example 2: How-To Instructions

### How to Apply for Leave

Follow these steps to submit a leave request:

1. **Navigate to the Leave Management section**
   - Click on the **Menu** icon in the top-left corner
   - Select **Leave Management** from the sidebar

2. **Create a new leave request**
   - Click the **+ New Request** button
   - Fill in the following details:
     - **Leave Type**: Select from CL, EL, or SL
     - **Start Date**: Choose your leave start date
     - **End Date**: Choose your leave end date
     - **Reason**: Provide a brief explanation

3. **Submit for approval**
   - Review your details
   - Click **Submit Request**
   - Your manager will be notified automatically

> **Important:** Leave requests should be submitted at least 2 days in advance for approval.

---

## Example 3: Employee Information

### Employee Profile: John Doe

| Field | Value |
|-------|-------|
| **Employee ID** | EMP-2024-001 |
| **Department** | Engineering |
| **Designation** | Senior Software Engineer |
| **Join Date** | 14 July 2024 |
| **Email** | john.doe@hephzibah.com |
| **Manager** | Jane Smith |

**Current Leave Balance:**
- 🏖️ Casual Leave: 8 days remaining
- 🌴 Earned Leave: 12 days remaining
- 🏥 Sick Leave: 6 days remaining

---

## Example 4: Technical Documentation

### API Authentication

To authenticate with the API, follow these steps:

#### 1. Obtain API Key

```bash
POST /api/admin/keys
{
  "name": "My API Key",
  "department_id": "dept-123"
}
```

#### 2. Use in Requests

Include the API key in your request headers:

```javascript
headers: {
  'Authorization': 'Bearer YOUR_API_KEY_HERE',
  'Content-Type': 'application/json'
}
```

#### 3. Response Format

Successful responses will return:

```json
{
  "status": "success",
  "data": { ... }
}
```

> **Security Note:** Never share your API keys publicly or commit them to version control.

---

## Example 5: Comparison Table

### Leave Types Comparison

| Leave Type | Annual Quota | Carry Forward | Requires Approval | Notice Period |
|------------|--------------|---------------|-------------------|---------------|
| **Casual Leave (CL)** | 12 days | No | Yes | 1 day |
| **Earned Leave (EL)** | 15 days | Yes (max 30) | Yes | 3 days |
| **Sick Leave (SL)** | 12 days | No | Medical cert required | Same day |
| **Restricted Holiday** | 3 days | No | Yes | 2 days |

---

## Formatting Guidelines

The AI will automatically format responses using:

- ✅ **Headers** (`###`) for section organization
- ✅ **Tables** for structured data
- ✅ **Bold** and *italic* for emphasis
- ✅ **Lists** (bullet and numbered) for steps
- ✅ **Code blocks** for technical content
- ✅ **Blockquotes** (`>`) for important notes
- ✅ **Emojis** for visual appeal

This ensures all chat responses are **clean, organized, and easy to read** in the frontend!
