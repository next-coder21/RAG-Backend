# 🌐 Hybrid Mode - RAG + Web Knowledge

## Overview

**Hybrid Mode** is a powerful new AI mode that combines:
1. **Your Internal Documents** (RAG - Retrieval Augmented Generation)
2. **General Web Knowledge** (LLM's training data)

This provides the best of both worlds - accurate company-specific information supplemented with broader context and recent developments.

---

## 🎯 How It Works

### Flow Diagram

```
User Query
    ↓
Search Internal Documents (RAG)
    ↓
┌─────────────────────────────────┐
│  Documents Found & Sufficient?  │
├─────────────────────────────────┤
│  YES → Use as primary source    │
│  NO  → Supplement with general  │
│        knowledge                │
└─────────────────────────────────┘
    ↓
Combine Both Sources
    ↓
Generate Comprehensive Answer
    ↓
Clearly Label Sources
```

---

## 📊 Mode Comparison

| Feature | Normal | Reasoning | Hybrid | Coding |
|---------|--------|-----------|--------|--------|
| **Uses Documents** | ✅ Only | ✅ Only | ✅ Primary | ✅ Primary |
| **Uses General Knowledge** | ❌ No | ❌ No | ✅ Yes | ✅ Limited |
| **Web Context** | ❌ No | ❌ No | ✅ Yes | ❌ No |
| **Source Attribution** | N/A | N/A | ✅ Yes | N/A |
| **Best For** | Company docs | Analysis | Mixed queries | Code generation |

---

## 🎨 Example Use Cases

### Use Case 1: Incomplete Documents

**Scenario:** You have holiday list but want to know about global holiday trends

**Query:** "What are our 2026 holidays and how do they compare to global trends?"

**Response:**
```markdown
### 🎉 Hephzibah Technologies India - Holidays 2026

#### According to Your Documents

| Date | Holiday | Type |
|------|---------|------|
| 1 Jan 2026 | New Year's Day | Public |
| 14 Jan 2026 | Pongal | Public |
...

#### Global Holiday Trends (General Knowledge)

Based on recent developments in workplace culture:

- **Flexible Holidays**: Many companies now offer 3-5 "floating" holidays
- **Mental Health Days**: 67% of Fortune 500 companies added mental health days in 2025
- **Cultural Diversity**: Average of 15 public + 8 restricted holidays globally

> **Your Company**: Hephzibah offers 11 public + 3 restricted holidays, which is competitive with industry standards.

#### Recommendations

1. ✅ Your restricted holiday policy aligns with global diversity trends
2. 💡 Consider adding 1-2 mental health/wellness days
3. 📊 Your total of 24 paid leaves exceeds the global average of 20
```

---

### Use Case 2: Technical Question Beyond Documents

**Query:** "What is our leave policy and how does it compare to Indian labor laws?"

**Response:**
```markdown
### 📋 Leave Policy Analysis

#### According to Your Documents

**Hephzibah Technologies Leave Entitlements:**
- Casual Leave (CL): 12 days/year
- Earned Leave (EL): 15 days/year
- Sick Leave (SL): 12 days/year
- **Total**: 39 days paid leave

#### Indian Labor Law Requirements (General Knowledge)

**Minimum Legal Requirements:**
- Earned Leave: 1 day per 20 days worked (≈ 15 days/year)
- Casual Leave: Not mandated by law, but 7-12 days is standard
- Sick Leave: Not mandated, but 6-12 days is common

> **Compliance Status**: ✅ Your company **exceeds** all legal requirements

#### Comparison Table

| Leave Type | Legal Minimum | Your Company | Difference |
|------------|---------------|--------------|------------|
| Earned Leave | 15 days | 15 days | ✅ Meets |
| Casual Leave | ~7 days | 12 days | ✅ +5 days |
| Sick Leave | ~6 days | 12 days | ✅ +6 days |
| **Total** | ~28 days | 39 days | ✅ +11 days |

**Key Insight**: Your company provides 39% more leave than the typical Indian company.
```

---

### Use Case 3: Current Events + Company Context

**Query:** "How should we handle remote work given our current policies?"

**Response:**
```markdown
### 🏠 Remote Work Analysis

#### Your Current Policy (From Documents)

According to your company handbook:
- Office hours: Monday-Friday, 9 AM - 6 PM
- Location: 3rd Floor, Tech Park, Chennai
- No specific remote work policy mentioned

#### Industry Trends (General Knowledge)

**2026 Remote Work Statistics:**
- 68% of IT companies offer hybrid work (2-3 days remote)
- 23% fully remote
- Only 9% fully on-site

**Benefits of Hybrid Model:**
1. ✅ 32% increase in employee satisfaction
2. ✅ 25% reduction in office space costs
3. ✅ Access to wider talent pool
4. ✅ Better work-life balance

> **Recommendation**: Consider implementing a hybrid policy (2-3 days remote) to stay competitive in talent acquisition.

#### Suggested Policy Framework

| Aspect | Recommendation |
|--------|----------------|
| **Remote Days** | 2-3 days/week |
| **Core Hours** | 10 AM - 4 PM (flexible start/end) |
| **Tools** | Slack, Zoom, Time tracking |
| **Eligibility** | After 3 months probation |
| **Review** | Quarterly performance check |
```

---

## 🔍 Source Attribution

Hybrid mode clearly labels information sources:

### Document Sources
- "According to your documents..."
- "Based on your company handbook..."
- "Your policy states..."

### General Knowledge
- "Based on general knowledge..."
- "From recent developments..."
- "Industry standards suggest..."
- "According to 2026 statistics..."

---

## ⚙️ Technical Implementation

### Backend (generator.py)

```python
elif mode == 'hybrid':
    return f"""[INST]
You are an intelligent hybrid assistant with access to both 
internal documents and general knowledge.

INTERNAL DOCUMENTS CONTEXT:
{context}

QUESTION: {query}

INSTRUCTIONS:
1. Analyze internal documents first
2. Supplement with general knowledge
3. Clearly indicate sources
4. Use rich markdown formatting
5. Provide comprehensive answers
[/INST]"""
```

### Frontend (chat.component.html)

```html
<select [(ngModel)]="aiMode">
  <option value="normal">Normal</option>
  <option value="reasoning">Reasoning</option>
  <option value="hybrid">Hybrid</option>  ← NEW
  <option value="coding">Coding</option>
</select>
```

---

## 🎯 When to Use Each Mode

### Use **Normal** Mode When:
- ✅ You only need information from your documents
- ✅ You want strict adherence to company policies
- ✅ External context is not needed

### Use **Reasoning** Mode When:
- ✅ You need detailed analysis of your documents
- ✅ You want step-by-step explanations
- ✅ You're making decisions based on internal data

### Use **Hybrid** Mode When:
- ✅ Your documents have incomplete information
- ✅ You want industry comparisons
- ✅ You need current trends or statistics
- ✅ You want broader context beyond your docs
- ✅ You're researching best practices

### Use **Coding** Mode When:
- ✅ You need code generation
- ✅ You want algorithm implementations
- ✅ You're solving programming problems

---

## 📋 Example Queries for Hybrid Mode

### Good Hybrid Queries

1. **"What are our holidays and how do they compare globally?"**
   - Uses: Your holiday list + global trends

2. **"Explain our leave policy and suggest improvements"**
   - Uses: Your policy + industry best practices

3. **"How does our salary structure compare to market rates?"**
   - Uses: Your structure + market data

4. **"What technologies should we adopt based on our current stack?"**
   - Uses: Your tech stack + emerging technologies

5. **"How can we improve employee retention?"**
   - Uses: Your HR policies + retention strategies

### Not Ideal for Hybrid

1. **"What is the exact leave balance for employee X?"**
   - Use Normal mode (document-only query)

2. **"Solve this LeetCode problem"**
   - Use Coding mode (no documents needed)

3. **"What is Python?"**
   - Use general chat (no documents needed)

---

## ✅ Benefits of Hybrid Mode

| Benefit | Description |
|---------|-------------|
| **Comprehensive** | Combines internal + external knowledge |
| **Up-to-date** | Includes recent trends and developments |
| **Contextual** | Provides industry comparisons |
| **Transparent** | Clear source attribution |
| **Flexible** | Adapts to information availability |
| **Practical** | Offers actionable recommendations |

---

## 🧪 Testing Hybrid Mode

### Test 1: Document + Context
**Query:** "What are our holidays and why do we have restricted holidays?"

**Expected:**
- ✅ Lists holidays from documents
- ✅ Explains cultural diversity concept (general knowledge)
- ✅ Clear source labels

### Test 2: Incomplete Documents
**Query:** "How does our leave policy compare to competitors?"

**Expected:**
- ✅ Shows your policy from documents
- ✅ Provides industry benchmarks (general knowledge)
- ✅ Comparison table

### Test 3: Current Events
**Query:** "Should we adopt AI tools in our workflow?"

**Expected:**
- ✅ References your current tools (if in documents)
- ✅ Discusses 2026 AI trends (general knowledge)
- ✅ Practical recommendations

---

## 🎨 Response Format

Hybrid mode responses follow this structure:

```markdown
### [Topic Title]

#### According to Your Documents
[Information from uploaded documents]

#### [Industry/General Context]
[Supplementary information from general knowledge]

> **Key Insight**: [Synthesis of both sources]

#### [Recommendations/Comparison]
[Actionable insights combining both]
```

---

## 🚀 Getting Started

1. **Select Hybrid Mode** from the dropdown
2. **Ask a query** that benefits from both sources
3. **Review the response** - notice source labels
4. **Compare** with Normal mode to see the difference

---

## 📊 Limitations

| Limitation | Mitigation |
|------------|------------|
| **LLM Knowledge Cutoff** | Training data may be outdated | Clearly states "as of [date]" |
| **No Real-time Web Search** | Cannot fetch live data | Uses training knowledge |
| **Source Accuracy** | General knowledge may be imprecise | Always prioritizes your documents |

**Note:** This is NOT a real-time web search. It uses the LLM's training data (knowledge cutoff) to supplement your documents.

---

## 🔮 Future Enhancements

Potential improvements:
- 🌐 Real-time web search integration (Bing/Google API)
- 📰 Recent news integration
- 📊 Live statistics and data
- 🔗 Automatic citation links

---

*Last Updated: February 5, 2026*
*Mode Added: Hybrid (4th AI mode)*
