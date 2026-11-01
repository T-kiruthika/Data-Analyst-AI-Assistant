// ============================================================
// FILE: frontend/src/App.jsx
// ============================================================
import React, { useState, useRef, useEffect } from 'react';
import {
  BarChart, Bar, LineChart, Line, ScatterChart, Scatter,
  PieChart, Pie, Cell, AreaChart, Area,
  RadarChart, Radar, PolarGrid, PolarAngleAxis, PolarRadiusAxis,
  ComposedChart, Treemap, ReferenceLine,
  XAxis, YAxis, CartesianGrid, Tooltip, Legend, ResponsiveContainer
} from 'recharts';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import {
  RefreshCw, Upload, Database, Send, Activity as ChartIcon,
  Eye, Download, AlertCircle, CheckCircle, XCircle, Edit,
  ChevronLeft, ChevronRight, Check, Search, Undo2, FileText, ShieldAlert,
  Minimize2, Maximize2, Sparkles, Filter, Menu
} from 'lucide-react';

export default function App() {
  const [files, setFiles] = useState([]);
  // --- UI LAYOUT & RESIZING STATE ---
  const [isSidebarOpen, setIsSidebarOpen] = useState(true);
  const [isChatOpen, setIsChatOpen] = useState(true);
  const [isCanvasMaximized, setIsCanvasMaximized] = useState(false);
  const [isChatMaximized, setIsChatMaximized] = useState(false);
  const [sidebarWidth, setSidebarWidth] = useState(300);
  const [chatWidth, setChatWidth] = useState(450);

  // --- DRAGGABLE RESIZER HANDLERS ---
  const startResizingSidebar = (e) => {
    e.preventDefault();
    document.body.style.userSelect = 'none';
    const onMouseMove = (e) => setSidebarWidth(Math.max(260, Math.min(e.clientX, 600)));
    const onMouseUp = () => {
      document.body.style.userSelect = '';
      document.removeEventListener('mousemove', onMouseMove);
      document.removeEventListener('mouseup', onMouseUp);
    };
    document.addEventListener('mousemove', onMouseMove);
    document.addEventListener('mouseup', onMouseUp);
  };

  const startResizingChat = (e) => {
    e.preventDefault();
    document.body.style.userSelect = 'none';
    const onMouseMove = (e) => setChatWidth(Math.max(350, Math.min(window.innerWidth - e.clientX, 800)));
    const onMouseUp = () => {
      document.body.style.userSelect = '';
      document.removeEventListener('mousemove', onMouseMove);
      document.removeEventListener('mouseup', onMouseUp);
    };
    document.addEventListener('mousemove', onMouseMove);
    document.addEventListener('mouseup', onMouseUp);
  };
  const [toasts, setToasts] = useState([]);

  const addToast = (msg, type = 'info') => {
    const id = Date.now();
    setToasts(prev => [...prev, { id, msg, type }]);
    // Auto-dismiss after 3.5 seconds
    setTimeout(() => {
      setToasts(prev => prev.filter(t => t.id !== id));
    }, 3500);
  };
  const [isUploading, setIsUploading] = useState(false);
  const [isCleaning, setIsCleaning] = useState(false);
  const [chatHistory, setChatHistory] = useState([
    { role: 'system', content: '### Executive Analytics Online\nI am connected to your sanitized datasets. Ask me to generate charts, identify trends, or summarize KPIs.' }
  ]);
  const [chatInput, setChatInput] = useState('');
  const [suggestedQuestions, setSuggestedQuestions] = useState([]);
  const [selectedChatFiles, setSelectedChatFiles] = useState([]);
  const [domainContext, setDomainContext] = useState('');
  const [activeChart, setActiveChart] = useState(null);
  const [dashboardMode, setDashboardMode] = useState('bento'); // 'single' | 'bento' | 'tree'
  const [showPredictiveOverlay, setShowPredictiveOverlay] = useState(true);
  const [activeCrossFilter, setActiveCrossFilter] = useState(null);
const [newBentoType, setNewBentoType] = useState('pie');

  // HITL State
  const [showHitlModal, setShowHitlModal] = useState(false);
  const [activeHitlFile, setActiveHitlFile] = useState(null);
  const [hitlActions, setHitlActions] = useState([]);
  const [isSubmittingHitl, setIsSubmittingHitl] = useState(false);

  // FORENSIC AUDIT STATE
  const [showAuditModal, setShowAuditModal] = useState(false);
  const [auditData, setAuditData] = useState(null);
  const [forensicSummary, setForensicSummary] = useState(null);
  const [isSummarizing, setIsSummarizing] = useState(false);

  // LIVE TELEMETRY STATE
  const [liveThoughts, setLiveThoughts] = useState([]);
  const [isThinkingOpen, setIsThinkingOpen] = useState(false);
  const [isThoughtsExpanded, setIsThoughtsExpanded] = useState(false);

  // DATABASE CONNECTOR STATE
  const [showDbModal, setShowDbModal] = useState(false);
  const [isConnectingDb, setIsConnectingDb] = useState(false);
  const [dbParams, setDbParams] = useState({
    type: 'postgresql', host: 'localhost', port: '5432', user: 'postgres', password: '', dbname: ''
  });

  const [expandedFile, setExpandedFile] = useState(null);
  const [fileSchema, setFileSchema] = useState([]);

  // ====================================================================
  // ====================================================================
  // Instead of a single modal, we track an array of open window objects
  const [openWindows, setOpenWindows] = useState([]);
  const [contextMenu, setContextMenu] = useState({ visible: false, x: 0, y: 0, col: null, windowId: null });
  const diagnosisCacheRef = useRef({});
  const fileInputRef = useRef(null);
  const bypassInputRef = useRef(null);
  const chatEndRef = useRef(null);

  // --- INITIALIZATION ---
  useEffect(() => {
    const fetchWorkspaceFiles = async () => {
      try {
        const res = await fetch('http://127.0.0.1:5000/api/workspace-files');
        if (res.ok) {
          const data = await res.json();
          if (data.files && data.files.length > 0) setFiles(data.files);
        }
      } catch (error) {}
    };

    const fetchInitialThoughts = async () => {
      try {
        const res = await fetch('http://127.0.0.1:5000/api/live-thoughts');
        if (res.ok) {
          const data = await res.json();
          if (data.length > 0) {
            setLiveThoughts(data);
            setIsThinkingOpen(true);
          }
        }
      } catch (e) {}
    };

    fetchWorkspaceFiles();
    fetchInitialThoughts();

    const handleVisibilityChange = () => {
      // If the user turns the screen back on or tabs back in, re-fetch the data safely!
      if (document.visibilityState === 'visible') {
        console.log("System waking up. Re-synchronizing Swarm state...");
        fetchWorkspaceFiles();
      }
    };

    document.addEventListener("visibilitychange", handleVisibilityChange);

    // Cleanup listener on unmount
    return () => {
      document.removeEventListener("visibilitychange", handleVisibilityChange);
    };
  }, []);

  // --- BACKGROUND STATUS POLLER ---
  // If any file is currently 'Processing', poll the server every 3 seconds to get the final result.
  useEffect(() => {
    const isAnyFileProcessing = files.some(f => f.status === 'Processing');
    let pollInterval;

    if (isAnyFileProcessing) {
      pollInterval = setInterval(async () => {
        try {
          const res = await fetch('http://127.0.0.1:5000/api/workspace-files');
          if (res.ok) {
            const data = await res.json();
            if (data.files) {
              setFiles(data.files); // Automatically updates 'Processing' to 'Sanitized' or 'Failed'
            }
          }
        } catch (e) {}
      }, 3000);
    }

    return () => clearInterval(pollInterval);
  }, [files]);

  useEffect(() => { chatEndRef.current?.scrollIntoView({ behavior: 'smooth' }); }, [chatHistory]);

  // 1. Listen to ALL AI processing states
  const isAnyAgentActive = isCleaning || isSubmittingHitl || isSummarizing || openWindows.some(w => w.isProcessing);

  useEffect(() => {
    let interval;
    if (isAnyAgentActive) {
      setIsThinkingOpen(true); // Auto-open terminal when any AI wakes up
      interval = setInterval(async () => {
        try {
          const res = await fetch('http://127.0.0.1:5000/api/live-thoughts');
          if (res.ok) setLiveThoughts(await res.json());
        } catch (e) {}
      }, 800);
    } else {
      clearInterval(interval);
      // We removed the auto-close timeout. The terminal stays on screen!
    }
    return () => clearInterval(interval);
  }, [isAnyAgentActive]);

  // Close context menu when clicking anywhere else
  useEffect(() => {
    const closeMenu = () => setContextMenu({ visible: false, x: 0, y: 0, col: null, windowId: null });
    window.addEventListener('click', closeMenu);
    return () => window.removeEventListener('click', closeMenu);
  }, []);

  const processFiles = async (fileArray) => {
    if (fileArray.length === 0) return;
    setIsUploading(true);
    const formData = new FormData();
    fileArray.forEach(file => formData.append('files', file));
    try {
      const res = await fetch('http://127.0.0.1:5000/api/upload', { method: 'POST', body: formData });
      const data = await res.json();
      if (res.ok) {
        setFiles(prev => [...prev, ...data.files.map(f => ({ name: f, status: 'Raw' }))]);
        addToast(`Received ${data.files.length} file(s).`, 'success');
      }
    } catch (error) {
      addToast('Upload failed.', 'error');
    }
    setIsUploading(false);
  };

  const handleBypassUpload = async (e) => {
    const fileArray = Array.from(e.target.files);
    if (fileArray.length === 0) return;
    const formData = new FormData();
    formData.append('file', fileArray[0]);
    try {
      const res = await fetch('http://127.0.0.1:5000/api/bypass-upload', { method: 'POST', body: formData });
      const data = await res.json();
      if (res.ok) {
        setFiles(prev => {
          const exists = prev.find(f => f.name === data.filename);
          if (exists) return prev.map(f => f.name === data.filename ? { ...f, status: 'Sanitized' } : f);
          return [...prev, { name: data.filename, status: 'Sanitized' }];
        });
      }
    } catch (error) {}
    e.target.value = null;
  };

  const handleDragOver = (e) => e.preventDefault();
  const handleDrop = (e) => {
    e.preventDefault();
    processFiles(Array.from(e.dataTransfer.files));
  };

  const triggerSwarm = async () => {
    setIsCleaning(true);
    addToast('Deploying micro-agents to Swarm...', 'info');
    try {
      const res = await fetch('http://127.0.0.1:5000/api/clean', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ context: domainContext })
      });
      const data = await res.json();

      if (res.ok) {
        const resultStatusMap = {};
        data.results.forEach(r => { resultStatusMap[r.file] = r.status; });
        setFiles(files.map(f => resultStatusMap[f.name] ? { ...f, status: resultStatusMap[f.name] } : { ...f, status: 'Failed' }));
        if (data.summary_chart) setActiveChart(data.summary_chart);
      } else {
        addToast(`System Failure: ${data.error || 'Unknown Error'}`, 'error');
        // Immediately revert all "Processing" files to "Failed" so they aren't stuck
        setFiles(prev => prev.map(f => f.status === 'Processing' ? { ...f, status: 'Failed' } : f));
      }
    } catch (error) {
      addToast('Network connection to the Swarm failed.', 'error');
      setFiles(prev => prev.map(f => f.status === 'Processing' ? { ...f, status: 'Failed' } : f));
    }
    setIsCleaning(false);
  };

  const clearVectorCache = async () => {
    try {
      const res = await fetch('http://127.0.0.1:5000/api/clear-cache', { method: 'POST' });
      if (res.ok) addToast('Vector cache cleared successfully!', 'success');
    } catch (e) {
      addToast('Failed to clear cache.', 'error');
    }
  };

  const revertFileToRaw = async (filename) => {
    addToast('Re-staging file and wiping AI memory...', 'info');
    try {
      const res = await fetch('http://127.0.0.1:5000/api/revert-to-raw', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ file: filename })
      });
      if (res.ok) {
        addToast(`Successfully re-staged ${filename} for Swarm cleaning.`, 'success');
        // Instantly refresh the UI to show it in the Raw pool
        const fRes = await fetch('http://127.0.0.1:5000/api/workspace-files');
        if (fRes.ok) setFiles((await fRes.json()).files || []);
      } else {
        addToast('Failed to find original backup in Audit Vault.', 'error');
      }
    } catch (e) {
      addToast('Network error during re-staging.', 'error');
    }
  };

  const toggleFileExpansion = async (filename) => {
    if (expandedFile === filename) {
      setExpandedFile(null); // Close if already open
      return;
    }
    setExpandedFile(filename);
    setFileSchema(['Loading schema...']);
    try {
      // Secretly fetch just 1 row from the preview endpoint to grab the column headers
      const res = await fetch('http://127.0.0.1:5000/api/preview', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ file: filename, page: 1, page_size: 1, search: '' })
      });
      if (res.ok) {
        const data = await res.json();
        setFileSchema(data.columns || []);
      } else {
        setFileSchema(['Schema unavailable (Clean file first)']);
      }
    } catch (e) {
      setFileSchema(['Error loading schema']);
    }
  };

  // --- FORENSICS & HITL ---
  const fetchAndShowAudit = async (filename) => {
    try {
      const res = await fetch(`http://127.0.0.1:5000/api/audit-log?file=${filename}`);
      if (res.ok) {
        const auditJson = await res.json();
        let reportMarkdown = "Report not found.";
        try {
          const repRes = await fetch(`http://127.0.0.1:5000/api/quality-report?file=${filename}`);
          if (repRes.ok) { const repData = await repRes.json(); reportMarkdown = repData.report || reportMarkdown; }
        } catch (e) {}

        setAuditData({ ...auditJson, report_markdown: reportMarkdown });
        setShowAuditModal(true);
        setIsSummarizing(true);
        try {
          const sumRes = await fetch('http://127.0.0.1:5000/api/forensic-summary', {
            method: 'POST', headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ file: filename, audit: JSON.stringify(auditJson.audit_trail), report: reportMarkdown })
          });
          if (sumRes.ok) { const sumData = await sumRes.json(); setForensicSummary(sumData.summary); }
        } catch (e) {}
        setIsSummarizing(false);
      }
    } catch (error) {}
  };

  // --- DOMAIN-AGNOSTIC ACTION & CUSTOM SCRIPT EXPLAINER ---
  const describeHitlAction = (action) => {
    const col = action.col || action.target_col || 'Entire Dataset';
    const act = action.action;

    // 1. If it's a custom_pandas_script, use AI 'purpose' + automatic Python-to-English decompiler
    if (act === 'custom_pandas_script') {
      if (action.purpose) return action.purpose;
      const code = String(action.pandas_code || '').trim();
      if (!code) {
        return ` warning: No Python script code was provided by the agent for '${col}'. Safe to Reject.`;
      }
      const parts = [];
      if (code.includes('.str.extract')) {
        const rx = code.match(/\.str\.extract\([r'"]+([^'"]+)['"]+\)/);
        parts.push(`Extracts text matching pattern ${rx ? `'${rx[1]}'` : ''} from '${col}' (non-matching values become NULL)`);
      }
      if (code.includes('.str.replace') || code.includes('.replace(')) {
        parts.push(`Replaces specific substrings or regex patterns inside '${col}'`);
      }
      if (code.includes('.str.split')) {
        parts.push(`Splits text strings in '${col}' by a delimiter and extracts a segment`);
      }
      if (code.includes('.str.strip') || code.includes('.str.lower') || code.includes('.str.upper') || code.includes('.str.title')) {
        parts.push(`Normalizes text casing and strips extra whitespace in '${col}'`);
      }
      if (code.includes('to_numeric')) {
        parts.push(`Coerces values in '${col}' into numeric floats (unparseable text becomes NaN)`);
      }
      if (code.includes('to_datetime')) {
        parts.push(`Converts values in '${col}' into standardized datetime timestamps`);
      }
      if (code.includes('.fillna(')) {
        parts.push(`Fills missing/NaN cells in '${col}' with a fallback value`);
      }
      if (code.includes('.clip(') || code.includes('np.where')) {
        parts.push(`Applies conditional mathematical bounds or rule-based replacement on '${col}'`);
      }
      if (parts.length > 0) {
        return `Custom Script Breakdown: ${parts.join(' → ')}.`;
      }
      return `Executes custom single-line Pandas logic on '${col}' (see exact code below).`;
    }

    // 2. Standard Tool Mechanics (100% Domain-Agnostic)
    const toolDescriptions = {
      drop_empty_rows: "Scans the entire dataset and moves 100% blank rows into the Quarantine Vault.",
      drop_empty_cols: "Removes columns that are 100% empty across all rows.",
      drop_duplicates: "Deduplicates the dataset by removing 100% identical rows.",
      drop_rows_where_null: `Moves rows where '${col}' is missing (NULL) into the Quarantine Vault.`,
      quarantine_nulls: `Isolates rows where '${col}' is missing (NULL) into the Quarantine Vault instead of keeping them in the main table.`,
      drop_invalid: `Isolates rows in '${col}' failing the domain rule (${action.condition || 'negative values < 0'}) into the Quarantine Vault.`,
      quarantine_invalid: `Isolates rows in '${col}' failing the domain rule (${action.condition || 'negative values < 0'}) into the Quarantine Vault.`,
      rename_col: `Renames column header '${col}' ➔ '${action.new_name || 'New Name'}'.`,
      drop_col: `Permanently removes column '${col}' from the dataset.`,
      set_header_row: `Promotes row index ${action.index ?? 0} to become the table's column headers.`,
      melt: `Unpivots wide columns (${Array.isArray(action.value_vars) ? action.value_vars.join(', ') : 'value columns'}) into long format.`,
      unpivot: "Converts wide-format columns into key-value rows.",
      extract_subheader: `Extracts embedded subheader rows from '${action.target_col || col}' into a new column '${action.new_col_name}'.`,
      flatten_nested_array: `Unpacks trapped lists/JSON arrays (e.g., ['A', 'B']) in '${col}' into clean comma-separated text ('A, B').`,
      coalesce_columns: `Fills missing values in '${action.target_col || col}' using non-null values from '${action.fallback_col}'.`,
      clean_currency: `Strips currency symbols ($, €, £, commas) in '${col}', maps 'FREE' ➔ 0.0, converts text placeholders ('TBD', 'Missing') ➔ NaN, and casts to numeric float.`,
      extract_numeric: `Extracts numeric digits/decimals from strings (such as '23%' ➔ 23.0 or '100ms' ➔ 100.0) in '${col}' and casts to float.`,
      to_datetime: `Parses mixed date formats and serial numbers in '${col}' into standardized ISO YYYY-MM-DD timestamps.`,
      to_categorical: `Converts '${col}' into a standardized categorical data type.`,
      standardize_boolean: `Maps boolean variants ('1'/'0', 'Yes'/'No', 'true'/'false') in '${col}' ➔ True/False (Warning: non-boolean text like 'Hybrid' becomes NULL).`,
      wipe_domain_violations: `Strips symbols and forces any non-numeric text strings in '${col}' ➔ NULL/NaN so mathematical operations won't crash (Warning: do not approve on pure text columns).`,
      to_numeric: `Strips symbols and converts '${col}' to numeric float (unparseable text strings become NaN).`,
      lower_case: `Converts all text in '${col}' to lowercase ('abc') and strips surrounding spaces.`,
      upper_case: `Converts all text in '${col}' to UPPERCASE ('ABC') and strips surrounding spaces.`,
      title_case: `Converts all text in '${col}' to Title Case ('Abc Def') and strips surrounding spaces.`,
      remove_special_chars: `Removes all non-alphanumeric punctuation and symbols from '${col}' (Warning: also removes decimal points if applied to numbers).`,
      pad_strings: `Zero-pads numeric strings in '${col}' to ${action.width || 5} digits (e.g., '8756' ➔ '08756').`,
      format_phone: `Strips punctuation/spaces and removes trailing '.0' float decimals from phone numbers in '${col}'.`,
      format_email: `Converts emails in '${col}' to lowercase and strips leading/trailing whitespace.`,
      repair_email_format: `Repairs malformed emails missing '@' in '${col}' using fallback domain '@${action.fallback_domain || 'unknown.com'}'.`,
      replace_value: `Replaces exact matches of '${action.old_val ?? '(unspecified)'}' ➔ '${action.new_val ?? '(unspecified)'}' inside column '${col}'.`,
      cross_column_math: `Calculates '${col}' ${action.operator || '+'} '${action.col2}' and stores the result in '${action.new_col_name}'.`,
      anonymize_pii: `Masks sensitive characters in emails (j***@domain.com) or phone numbers (***-1234) in '${col}'.`,
      fill_null_value: `Fills missing (NULL) cells in '${col}' with constant value '${action.value ?? action.fill_val ?? 'Unknown'}' and tracks changes in '${col}_is_imputed'.`,
      fill_null_zero: `Fills missing (NULL) cells in '${col}' with 0 and tracks changes in '${col}_is_imputed'.`,
      fill_null_mean: `Fills missing (NULL) cells in '${col}' with the column's mathematical Mean (average) and adds '${col}_is_imputed'.`,
      fill_null_median: `Fills missing (NULL) cells in '${col}' with the outlier-resistant Median (middle value) and adds '${col}_is_imputed'.`,
      fill_null_cohort_median: `Fills missing (NULL) cells in '${col}' using the Median of each peer group in [${Array.isArray(action.groupby_cols) ? action.groupby_cols.join(', ') : action.groupby_cols}].`,
      fill_null_cohort_mean: `Fills missing (NULL) cells in '${col}' using the Mean of each peer group in [${Array.isArray(action.groupby_cols) ? action.groupby_cols.join(', ') : action.groupby_cols}].`,
      fill_null_ffill: `Forward-fills missing values in '${col}' using the last valid preceding row.`,
      fill_null_bfill: `Backward-fills missing values in '${col}' using the next valid following row.`,
      flag_missing: `Preserves NULL values in '${col}' without guessing and adds a boolean '${col}_is_missing' provenance flag column.`,
      winsorize: `Caps extreme values in '${col}' at the 1st and 99th percentiles.`,
      drop_outliers_zscore: `Isolates statistical outliers in '${col}' (Z-Score > ${action.threshold || 3.0}) into the Quarantine Vault.`,
      zscore_filter: `Isolates statistical outliers in '${col}' (Z-Score > ${action.threshold || 3.0}) into the Quarantine Vault.`,
      quarantine_outliers: `Isolates statistical outliers (Z-Score > ${action.threshold || 3.0}, 3x IQR, or probability > 1.0) in '${col}' into the Quarantine Vault.`,
      clip_iqr: `Clips extreme values in '${col}' to the 1.5x Interquartile Range (IQR) boundaries.`,
      flag_outliers: `Keeps all rows in '${col}' and adds a boolean '${col}_is_outlier' flag column for values outside 1.5x IQR.`,
      fuzzy_match: `Clusters and standardizes strings in '${col}' that have >= ${action.threshold || 85}% Levenshtein similarity.`,
      fuzzy_dedupe: `Merges near-duplicate strings in '${col}' with >= ${action.threshold || 85}% similarity (Warning: do not approve on numbered names like 'User 1', 'User 2').`,
      canonicalize: `Standardizes category variants in '${col}' using the explicit before ➔ after mapping below.`,
      semantic_cluster: `Groups phonetic/spelling variants in '${col}' to their most frequent canonical spelling.`,
      derive_category_from_text: `Aligns mismatched categories in '${col}' by extracting the true category keyword from '${action.source_col || 'the item/name column'}'.`,
      ai_semantic_mapping: `Uses the Semantic Mapper AI to expand abbreviations and normalize categories in '${col}' (Context: ${action.context || 'General'}).`,
      geocode_address: `Queries Nominatim API to generate '${col}_lat' and '${col}_lon' coordinates.`,
      validate_lat_lon: `Validates latitude (-90 to 90) in '${action.lat_col}' and longitude (-180 to 180) in '${action.lon_col}'.`,
      standardize_country_codes: `Trims and converts country codes in '${col}' to uppercase ISO format.`,
      standardize_zipcode: `Strips '.0' float decimals and zero-pads 4-digit postal codes in '${col}' to 5-digit strings (e.g., '8756' ➔ '08756').`,
      left_join: `Left-joins current dataset with '${action.target_file || action.right_file}' matching '${action.left_on}' = '${action.right_on}'.`,
      inner_join: `Inner-joins current dataset with '${action.target_file || action.right_file}' matching '${action.left_on}' = '${action.right_on}'.`
    };

    return toolDescriptions[act] || `Applies '${act}' transformation on column '${col}'.`;
  };

  const openHitlReview = async (filename) => {
    setActiveHitlFile(filename);
    setShowHitlModal(true);
    try {
      const res = await fetch(`http://127.0.0.1:5000/api/hitl/pending?file=${filename}`);
      if (res.ok) { const data = await res.json(); setHitlActions(data.actions || []); }
    } catch (error) {}
  };

  const submitHitlReview = async () => {
    setIsSubmittingHitl(true);
    const approvedActions = hitlActions.filter(a => a.decision !== 'reject');

    setShowHitlModal(false);
    setIsThinkingOpen(true);
    addToast('Deploying steered actions to Swarm...', 'info');

    try {
      const res = await fetch('http://127.0.0.1:5000/api/hitl/approve', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ file: activeHitlFile, actions: approvedActions })
      });

      const data = await res.json();

      if (res.ok) {
        const finalStatus = data.new_status || 'Sanitized';
        setFiles(files.map(f => f.name === activeHitlFile ? { ...f, status: finalStatus } : f));
        addToast(`HITL executed. Status: ${finalStatus}`, 'success');
      } else {
        addToast(`HITL Error: ${data.error || 'Failed to queue actions.'}`, 'error');
      }
    } catch (error) {
      addToast('Network error during HITL submission.', 'error');
    }
    setIsSubmittingHitl(false);
  };

  // ====================================================================
  // ====================================================================

  const openGridWindow = async (filename) => {
    // Check if already open
    if (openWindows.some(w => w.filename === filename)) {
      setOpenWindows(openWindows.map(w => w.filename === filename ? { ...w, isMinimized: false } : w));
      return;
    }

    const newWindowId = Date.now().toString();
    const newWindow = {
      id: newWindowId,
      filename: filename,
      isMinimized: false,
      data: [],
      columns: [],
      page: 1,
      totalPages: 1,
      score: null,
      residualDirt: [],
      copilotDiagnosis: "Scanning data profile...",
      quickFixes: [],
      searchQuery: '',
      dirtRegex: '',
      showHeatmap: true,
      isolateDirt: false,
      copilotInput: '',
      copilotFeedback: null,
      pendingOverride: null,
      isProcessing: false,
      editingCell: { rowIndex: null, col: null, value: '' },
      selectedRows: []
    };

    setOpenWindows(prev => [...prev, newWindow]);
    await refreshWindowData(newWindowId, filename, 1, '', false);
  };

  const closeWindow = (id) => setOpenWindows(prev => prev.filter(w => w.id !== id));

  const toggleMinimize = (id) => setOpenWindows(prev => prev.map(w => w.id === id ? { ...w, isMinimized: !w.isMinimized } : w));

  const updateWindow = (id, updates) => {
    setOpenWindows(prev => prev.map(w => w.id === id ? { ...w, ...updates } : w));
  };

  const refreshWindowData = async (id, filename, page = 1, search = '', isolate = false) => {
    updateWindow(id, { isProcessing: true });

    try {
      // 1. Fetch Grid Data & Heatmap Coordinates
      const res = await fetch('http://127.0.0.1:5000/api/preview', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ file: filename, page, page_size: 50, search })
      });

      let gridData = [];
      let cols = [];
      let totPages = 1;

      if (res.ok) {
        const data = await res.json();
        gridData = data.data;
        cols = data.columns;
        totPages = data.total_pages;
      }

      // 2. Fetch Fresh Score & Residual Dirt
      const scoreRes = await fetch('http://127.0.0.1:5000/api/rescore', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ file: filename })
      });

      let scoreObj = null;
      let dirtList = [];
      if (scoreRes.ok) {
        const sData = await scoreRes.json();
        scoreObj = sData.quality_report;
        dirtList = scoreObj.residual_dirt || [];
        if (sData.status) {
          const cleanName = filename.replace('full_cleaned_', '');
          setFiles(prev => prev.map(f => f.name === cleanName ? { ...f, status: sData.status } : f));
        }
      }

      const newDirtString = JSON.stringify(dirtList);

      // 3. Immediately Update Grid UI (Pulled OUT of setState to prevent double-firing)
      updateWindow(id, {
        data: gridData, columns: cols, page, totalPages: totPages,
        score: scoreObj, residualDirt: dirtList, isProcessing: true
      });

      // 4. SMART CACHE & DIAGNOSIS LOGIC
      if (dirtList.length === 0) {
        // If it's clean, wipe the cache immediately so ghost chips disappear
        delete diagnosisCacheRef.current[filename];
        updateWindow(id, {
          copilotDiagnosis: "✨ The dataset is fully sanitized. No residual issues detected.",
          quickFixes: [], dirtRegex: '', isProcessing: false
        });
        return;
      }

      const cached = diagnosisCacheRef.current[filename];

      // Only hit the cache if the exact dirt signature hasn't changed
      if (cached && cached.dirtString === newDirtString) {
        updateWindow(id, {
          copilotDiagnosis: cached.summary,
          quickFixes: cached.quickFixes,
          dirtRegex: cached.dirtRegex,
          isProcessing: false
        });
      } else {
        const diagRes = await fetch('http://127.0.0.1:5000/api/editor-diagnosis', {
          method: 'POST', headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ file: filename })
        });

        if (diagRes.ok) {
          const diagData = await diagRes.json();
          diagnosisCacheRef.current[filename] = {
            dirtString: newDirtString,
            summary: diagData.summary || "Review the residual dirt checklist.",
            quickFixes: diagData.quick_fixes || [],
            dirtRegex: diagData.dirt_regex || ''
          };
          updateWindow(id, {
            copilotDiagnosis: diagnosisCacheRef.current[filename].summary,
            quickFixes: diagnosisCacheRef.current[filename].quickFixes,
            dirtRegex: diagnosisCacheRef.current[filename].dirtRegex,
            isProcessing: false
          });
        } else {
          updateWindow(id, { isProcessing: false });
        }
      }
    } catch (error) {
      console.error(error);
      updateWindow(id, { isProcessing: false });
    }
  };

  const executeCopilotCommand = async (id, filename, directive, forceOverride = false, plannedActions = null) => {
    if (!directive || !directive.trim()) return;

    // Clear old feedback and pending confirmation when starting a new process
    updateWindow(id, { isProcessing: true, copilotInput: '', copilotFeedback: null, pendingOverride: null });

    try {
      const res = await fetch('http://127.0.0.1:5000/api/editor-copilot', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          file: filename,
          directive,
          force_override: forceOverride,
          planned_actions: plannedActions
        })
      });
      const data = await res.json();

      if (res.ok && data.requires_confirmation) {
        // Guardrail intercepted a protected action! Show exact column + action confirmation banner in Editor
        updateWindow(id, {
          isProcessing: false,
          pendingOverride: {
            warning: data.warning,
            directive: data.directive || directive,
            plannedActions: data.planned_actions || []
          }
        });
        return;
      }

      if (res.ok) {
        delete diagnosisCacheRef.current[filename];
        await refreshWindowData(id, filename, 1, '', false);
        const actionSummary = (data.executed_actions || [])
          .map(a => `${a.action} on '${a.col || 'Dataset'}'`)
          .join(', ');
        updateWindow(id, {
          copilotFeedback: `✅ Success: Executed "${directive}"${actionSummary ? ` [${actionSummary}]` : ''}`,
          pendingOverride: null
        });
      } else {
        updateWindow(id, { copilotFeedback: `⚠️ Error executing command: ${data.error || 'Unknown error'}`, isProcessing: false });
      }
    } catch (error) {
      updateWindow(id, { copilotFeedback: `⚠️ Network error.`, isProcessing: false });
    }
  };

  const undoLastAction = async (id, filename) => {
    updateWindow(id, { isProcessing: true });
    try {
      const res = await fetch('http://127.0.0.1:5000/api/undo-action', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ file: filename })
      });
      if (res.ok) {
        const win = openWindows.find(w => w.id === id);
        await refreshWindowData(id, filename, win.page, win.searchQuery, win.isolateDirt);
      } else alert("No previous action to undo.");
    } catch (error) {}
    updateWindow(id, { isProcessing: false });
  };

  const saveCellEdit = async (id, filename, rowIndex, colName, newVal, trueRowId) => {
    if (rowIndex === null) return;
    try {
      const res = await fetch('http://127.0.0.1:5000/api/edit-cell', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ file: filename, true_row_id: trueRowId, col: colName, new_val: newVal })
      });
      if (res.ok) {
        const win = openWindows.find(w => w.id === id);
        await refreshWindowData(id, filename, win.page, win.searchQuery, win.isolateDirt);
      }
    } catch (error) {}
    updateWindow(id, { editingCell: { rowIndex: null, col: null, value: '' } });
  };

  const finalizeEdits = (id, filename, scoreObj) => {
    if (scoreObj && scoreObj.final_score >= 90) {
      setFiles(files.map(f => f.name === filename ? { ...f, status: 'Sanitized' } : f));
      closeWindow(id);
    }
  };

  const handleSendMessage = async () => {
    if (!chatInput.trim()) return;
    const userMessage = chatInput;
    setChatHistory(prev => [...prev, { role: 'user', content: userMessage }]);
    setChatInput('');

    if (selectedChatFiles.length === 0) {
      addToast('Please check the box next to at least one Sanitized dataset to analyze.', 'error');
      return;
    }

    try {
      const res = await fetch('http://127.0.0.1:5000/api/chat', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ message: userMessage, files: selectedChatFiles })
      });
      const data = await res.json();
      if (res.ok) {
        if (data.chart_data) {
          setActiveChart({ ...data.chart_data, kpis: data.kpis });
        } else if (data.kpis && data.kpis.length > 0) {
          setActiveChart({ type: 'kpi_only', kpis: data.kpis });
        }

        const safeNarrative = data.narrative ? data.narrative : "The numerical analysis and chart generation has been completed successfully.";
        const safeTables = data.tables ? `\n\n${data.tables}` : '';
        const systemReply = `${safeNarrative}${safeTables}`;

        setChatHistory(prev => [...prev, {
          role: 'system',
          content: systemReply,
          reportPayload: {
            query: userMessage,
            datasets: [...selectedChatFiles],
            kpis: data.kpis || [],
            narrative: safeNarrative,
            tables: data.tables || '',
            chart_data: data.chart_data || null,
            includedInReport: true
          }
        }]);

        if (data.suggested_questions && data.suggested_questions.length > 0) {
            setSuggestedQuestions(data.suggested_questions);
        }
      } else {
        addToast(`Analyst Error: ${data.error}`, 'error');
      }
    } catch (error) {
      addToast('Connection to Data Analyst failed.', 'error');
    }
  };

  const downloadMarkdownTableAsCsv = (tableElement) => {
    if (!tableElement) return;
    const rows = Array.from(tableElement.querySelectorAll('tr'));
    const csvContent = rows.map(row => {
      const cells = Array.from(row.querySelectorAll('th, td'));
      return cells.map(cell => `"${(cell.innerText || '').replace(/"/g, '""').trim()}"`).join(',');
    }).join('\n');
    const blob = new Blob([csvContent], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `executive_table_${Date.now()}.csv`;
    a.click();
    URL.revokeObjectURL(url);
  };

  // --- NATIVE MERMAID.JS FLOWCHART RENDERER (DYNAMIC CDN LOADER) ---
  const MermaidDiagram = ({ chart }) => {
    const containerRef = useRef(null);
    useEffect(() => {
      let isMounted = true;
      const renderMermaid = async () => {
        if (!window.mermaid) {
          await new Promise((resolve, reject) => {
            const s = document.createElement('script');
            s.src = 'https://cdn.jsdelivr.net/npm/mermaid@10/dist/mermaid.min.js';
            s.onload = resolve;
            s.onerror = reject;
            document.head.appendChild(s);
          });
          window.mermaid.initialize({ startOnLoad: false, theme: 'dark' });
        }
        if (isMounted && containerRef.current && window.mermaid) {
          try {
            const id = `mermaid-${Math.random().toString(36).substring(2, 9)}`;
            const { svg } = await window.mermaid.render(id, chart);
            if (containerRef.current) containerRef.current.innerHTML = svg;
          } catch (err) {
            if (containerRef.current) containerRef.current.innerText = chart;
          }
        }
      };
      renderMermaid();
      return () => { isMounted = false; };
    }, [chart]);

    return (
      <div className="my-3 p-4 rounded-xl bg-slate-950 border border-cyan-900/50 shadow-inner overflow-x-auto">
        <div className="text-[10px] font-mono uppercase tracking-widest text-cyan-400 font-bold mb-2">
          ⚡ Architecture & Process Flowchart (Mermaid.js)
        </div>
        <div ref={containerRef} className="flex justify-center text-xs text-slate-300" />
      </div>
    );
  };

  // --- INTERACTIVE AI DRILL-DOWN TRIGGER ---
  const triggerAiDrillDown = (dimKey, dimVal, metricKey) => {
    const drillPrompt = `Drill down deeply into ${dimKey} = '${dimVal}'. Show all underlying records, key drivers of ${metricKey}, and sub-segment breakdown.`;
    setChatInput(drillPrompt);
    setTimeout(() => {
      document.getElementById('send-chat-btn')?.click();
    }, 80);
  };

  // --- UNIVERSAL SINGLE CHART RENDERER (8 CHART TYPES + PREDICTIVE OVERLAYS + CROSS-FILTER CLICK) ---
  const renderSingleChartCanvas = (chartConfig, isCompact = false) => {
    if (!chartConfig || !chartConfig.data || chartConfig.data.length === 0) return null;
    const rawType = String(chartConfig.type || 'bar').toLowerCase();
    const { data, xAxisKey, yAxisKey: providedYAxis, yAxisKey2, mean_val } = chartConfig;
    const COLORS = ['#0ea5e9', '#10b981', '#f59e0b', '#8b5cf6', '#ec4899', '#f43f5e', '#3b82f6', '#14b8a6'];
    const yAxisKey = providedYAxis || Object.keys(data[0]).find(k => k !== xAxisKey && !k.startsWith('_')) || 'value';

    // Apply Cross-Filter highlight if active
    const displayData = activeCrossFilter && activeCrossFilter.key === xAxisKey
      ? data
      : data;

    const handleNodeClick = (entry) => {
      const clickedVal = entry?.[xAxisKey] || entry?.name || entry?.payload?.[xAxisKey];
      if (!clickedVal) return;
      if (activeCrossFilter && activeCrossFilter.val === String(clickedVal)) {
        setActiveCrossFilter(null);
      } else {
        setActiveCrossFilter({ key: xAxisKey, val: String(clickedVal), metric: yAxisKey });
      }
    };

    return (
      <ResponsiveContainer width="100%" height="100%">
        {rawType === 'bar' ? (
          <BarChart data={displayData} margin={{ top: 12, right: 24, left: 0, bottom: 20 }}>
            <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" vertical={false} />
            <XAxis dataKey={xAxisKey} stroke="#64748b" tick={{ fill: '#94a3b8', fontSize: 11 }} />
            <YAxis stroke="#64748b" tick={{ fill: '#94a3b8', fontSize: 11 }} />
            <Tooltip contentStyle={{ backgroundColor: '#0f172a', borderColor: '#1e293b', color: '#f8fafc', borderRadius: '8px' }} />
            {showPredictiveOverlay && mean_val !== undefined && (
              <ReferenceLine y={mean_val} stroke="#f59e0b" strokeDasharray="4 4" label={{ value: `Avg: ${mean_val}`, fill: '#f59e0b', fontSize: 10, position: 'insideTopRight' }} />
            )}
            <Bar dataKey={yAxisKey} radius={[5, 5, 0, 0]} cursor="pointer" onClick={handleNodeClick}>
              {displayData.map((entry, idx) => {
                const isSelected = !activeCrossFilter || String(entry[xAxisKey]) === activeCrossFilter.val;
                return <Cell key={`bar-${idx}`} fill={COLORS[idx % COLORS.length]} fillOpacity={isSelected ? 1 : 0.25} />;
              })}
            </Bar>
          </BarChart>
        ) : rawType === 'composed' ? (
          <ComposedChart data={displayData} margin={{ top: 12, right: 24, left: 0, bottom: 20 }}>
            <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" vertical={false} />
            <XAxis dataKey={xAxisKey} stroke="#64748b" tick={{ fill: '#94a3b8', fontSize: 11 }} />
            <YAxis stroke="#64748b" tick={{ fill: '#94a3b8', fontSize: 11 }} />
            <Tooltip contentStyle={{ backgroundColor: '#0f172a', borderColor: '#1e293b', color: '#f8fafc', borderRadius: '8px' }} />
            <Legend wrapperStyle={{ fontSize: '11px' }} />
            {showPredictiveOverlay && mean_val !== undefined && (
              <ReferenceLine y={mean_val} stroke="#10b981" strokeDasharray="4 4" />
            )}
            <Bar dataKey={yAxisKey} name={yAxisKey} fill="#0ea5e9" radius={[4, 4, 0, 0]} cursor="pointer" onClick={handleNodeClick} />
            {yAxisKey2 && <Bar dataKey={yAxisKey2} name={yAxisKey2} fill="#8b5cf6" radius={[4, 4, 0, 0]} />}
            {displayData[0]?._trendline !== undefined && (
              <Line type="monotone" dataKey="_trendline" name="Predictive Trendline" stroke="#f59e0b" strokeWidth={2.5} strokeDasharray="5 5" dot={{ r: 3, fill: '#f59e0b' }} />
            )}
          </ComposedChart>
        ) : rawType === 'line' ? (
          <LineChart data={displayData} margin={{ top: 12, right: 24, left: 0, bottom: 20 }}>
            <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" vertical={false} />
            <XAxis dataKey={xAxisKey} stroke="#64748b" tick={{ fill: '#94a3b8', fontSize: 11 }} />
            <YAxis stroke="#64748b" tick={{ fill: '#94a3b8', fontSize: 11 }} />
            <Tooltip contentStyle={{ backgroundColor: '#0f172a', borderColor: '#1e293b', color: '#f8fafc', borderRadius: '8px' }} />
            <Legend wrapperStyle={{ fontSize: '11px' }} />
            {showPredictiveOverlay && mean_val !== undefined && (
              <ReferenceLine y={mean_val} stroke="#f59e0b" strokeDasharray="4 4" label={{ value: `Mean: ${mean_val}`, fill: '#f59e0b', fontSize: 10 }} />
            )}
            <Line type="monotone" dataKey={yAxisKey} stroke="#10b981" strokeWidth={3} dot={{ r: 4, fill: '#10b981' }} activeDot={{ r: 6, onClick: (_, payload) => handleNodeClick(payload?.payload) }} />
            {showPredictiveOverlay && displayData[0]?._trendline !== undefined && (
              <Line type="monotone" dataKey="_trendline" name="Linear Regression Forecast" stroke="#f59e0b" strokeWidth={2} strokeDasharray="5 5" dot={false} />
            )}
          </LineChart>
        ) : rawType === 'area' ? (
          <AreaChart data={displayData} margin={{ top: 12, right: 24, left: 0, bottom: 20 }}>
            <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" vertical={false} />
            <XAxis dataKey={xAxisKey} stroke="#64748b" tick={{ fill: '#94a3b8', fontSize: 11 }} />
            <YAxis stroke="#64748b" tick={{ fill: '#94a3b8', fontSize: 11 }} />
            <Tooltip contentStyle={{ backgroundColor: '#0f172a', borderColor: '#1e293b', color: '#f8fafc', borderRadius: '8px' }} />
            {showPredictiveOverlay && mean_val !== undefined && (
              <ReferenceLine y={mean_val} stroke="#f59e0b" strokeDasharray="4 4" />
            )}
            <Area type="monotone" dataKey={yAxisKey} stroke="#8b5cf6" strokeWidth={2.5} fill="#8b5cf6" fillOpacity={0.3} />
            {showPredictiveOverlay && displayData[0]?._trendline !== undefined && (
              <Area type="monotone" dataKey="_trendline" name="Predictive Trend" stroke="#f59e0b" fill="none" strokeDasharray="4 4" />
            )}
          </AreaChart>
        ) : rawType === 'pie' ? (
          <PieChart margin={{ top: 5, right: 20, left: 0, bottom: 10 }}>
            <Tooltip contentStyle={{ backgroundColor: '#0f172a', borderColor: '#1e293b', color: '#f8fafc', borderRadius: '8px' }} />
            <Legend wrapperStyle={{ fontSize: '11px', color: '#94a3b8' }} />
            <Pie data={displayData} dataKey={yAxisKey} nameKey={xAxisKey} cx="50%" cy="50%" innerRadius={isCompact ? 38 : 58} outerRadius={isCompact ? 68 : 96} paddingAngle={4} cursor="pointer" onClick={handleNodeClick}>
              {displayData.map((entry, idx) => {
                const isSelected = !activeCrossFilter || String(entry[xAxisKey]) === activeCrossFilter.val;
                return <Cell key={`pie-${idx}`} fill={COLORS[idx % COLORS.length]} fillOpacity={isSelected ? 1 : 0.25} stroke="transparent" />;
              })}
            </Pie>
          </PieChart>
        ) : rawType === 'radar' ? (
          <RadarChart cx="50%" cy="50%" outerRadius={isCompact ? "65%" : "75%"} data={displayData}>
            <PolarGrid stroke="#334155" />
            <PolarAngleAxis dataKey={xAxisKey} tick={{ fill: '#94a3b8', fontSize: 10 }} />
            <PolarRadiusAxis stroke="#475569" tick={{ fill: '#64748b', fontSize: 9 }} />
            <Tooltip contentStyle={{ backgroundColor: '#0f172a', borderColor: '#1e293b', color: '#f8fafc', borderRadius: '8px' }} />
            <Radar name={yAxisKey} dataKey={yAxisKey} stroke="#0ea5e9" fill="#0ea5e9" fillOpacity={0.4} />
          </RadarChart>
        ) : rawType === 'treemap' ? (
          <Treemap
            data={displayData.map((d, i) => ({ name: String(d[xAxisKey]), size: Math.abs(Number(d[yAxisKey]) || 0), fill: COLORS[i % COLORS.length] }))}
            dataKey="size"
            nameKey="name"
            stroke="#0f172a"
            fill="#0ea5e9"
            onClick={(node) => handleNodeClick({ [xAxisKey]: node?.name })}
          >
            <Tooltip contentStyle={{ backgroundColor: '#0f172a', borderColor: '#1e293b', color: '#f8fafc', borderRadius: '8px' }} />
          </Treemap>
        ) : (
          <ScatterChart margin={{ top: 12, right: 24, left: 0, bottom: 20 }}>
            <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
            <XAxis type="number" dataKey={xAxisKey} name={xAxisKey} stroke="#64748b" tick={{ fill: '#94a3b8', fontSize: 11 }} />
            <YAxis type="number" dataKey={yAxisKey} name={yAxisKey} stroke="#64748b" tick={{ fill: '#94a3b8', fontSize: 11 }} />
            <Tooltip contentStyle={{ backgroundColor: '#0f172a', borderColor: '#1e293b', color: '#f8fafc', borderRadius: '8px' }} cursor={{ strokeDasharray: '3 3' }} />
            <Scatter name={`${xAxisKey} vs ${yAxisKey}`} data={displayData} fill="#f59e0b" cursor="pointer" onClick={handleNodeClick} />
          </ScatterChart>
        )}
      </ResponsiveContainer>
    );
  };

  // --- NATIVE POWERBI-STYLE DIVISION / DECOMPOSITION TREE RENDERER ---
  const renderDivisionTree = (tree) => {
    if (!tree || !tree.branches) {
      return <div className="text-xs text-slate-500 text-center py-12">Division Tree requires at least 1 categorical and 1 numeric dimension.</div>;
    }
    return (
      <div className="flex-1 overflow-y-auto pr-2 space-y-4">
        <div className="bg-slate-950 border border-cyan-800/60 rounded-xl p-4 flex items-center justify-between shadow-lg">
          <div>
            <span className="text-[10px] font-mono uppercase tracking-widest text-cyan-400 font-bold">Root Aggregate Metric</span>
            <h4 className="text-lg font-black text-white">{tree.metric} <span className="text-xs font-normal text-slate-400">by {tree.primary_dim} {tree.secondary_dim ? `➔ ${tree.secondary_dim}` : ''}</span></h4>
          </div>
          <div className="text-right">
            <span className="text-[10px] uppercase text-slate-500 font-bold block">Total Volume</span>
            <span className="text-2xl font-mono font-black text-emerald-400">{Number(tree.total).toLocaleString()}</span>
          </div>
        </div>

        <div className="space-y-3 pl-4 border-l-2 border-cyan-800/50">
          {tree.branches.map((b, idx) => (
            <div key={idx} className="bg-slate-950/80 border border-slate-800 hover:border-cyan-800/60 rounded-xl p-3.5 transition-all">
              <div className="flex items-center justify-between mb-1.5">
                <div className="flex items-center gap-2">
                  <span className="w-2 h-2 rounded-full bg-cyan-400"></span>
                  <span className="text-xs font-bold text-slate-100">{b.name}</span>
                  <span className="text-[10px] font-mono text-slate-500">({b.count} records | Avg: {b.mean})</span>
                </div>
                <div className="flex items-center gap-3">
                  <span className="text-xs font-mono font-bold text-cyan-300">{Number(b.value).toLocaleString()} ({b.pct}%)</span>
                  <button
                    onClick={() => triggerAiDrillDown(tree.primary_dim, b.name, tree.metric)}
                    className="px-2 py-0.5 rounded bg-cyan-950 hover:bg-cyan-900 border border-cyan-800 text-[9px] font-bold text-cyan-300 uppercase tracking-wider"
                  >
                    🔍 Drill Down
                  </button>
                </div>
              </div>
              <div className="w-full h-2 bg-slate-900 rounded-full overflow-hidden mb-2">
                <div className="h-full bg-gradient-to-r from-cyan-500 to-emerald-400 rounded-full" style={{ width: `${Math.min(100, b.pct)}%` }} />
              </div>

              {b.children && b.children.length > 0 && (
                <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 mt-2.5 pt-2.5 border-t border-slate-900">
                  {b.children.map((ch, cIdx) => (
                    <div key={cIdx} onClick={() => triggerAiDrillDown(tree.secondary_dim, ch.name, tree.metric)} className="bg-slate-900/70 hover:bg-slate-900 border border-slate-800/80 rounded-lg p-2 cursor-pointer transition-colors">
                      <div className="text-[10px] text-slate-400 truncate font-medium">{ch.name}</div>
                      <div className="text-xs font-mono font-bold text-emerald-400 mt-0.5">{Number(ch.value).toLocaleString()} <span className="text-[9px] text-slate-500">({ch.pct_of_branch}%)</span></div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          ))}
        </div>
      </div>
    );
  };

  // Helper: Simultaneously updates activeChart on canvas AND syncs the latest chart state into the most recent chat bubble for PDF export!
  const updateActiveChartAndSyncReport = (updater) => {
    setActiveChart(prev => {
      const next = typeof updater === 'function' ? updater(prev) : updater;
      setChatHistory(hist => {
        const lastIdx = [...hist].reverse().findIndex(m => m.reportPayload);
        if (lastIdx === -1) return hist;
        const targetIdx = hist.length - 1 - lastIdx;
        return hist.map((m, i) => i === targetIdx ? {
          ...m,
          reportPayload: { ...m.reportPayload, chart_data: next }
        } : m);
      });
      return next;
    });
  };

  const renderChart = () => {
    if (!activeChart) return null;
    const rawType = String(activeChart.type || 'bar').toLowerCase();
    const { data, xAxisKey, yAxisKey: providedYAxis, kpis, sub_charts = [], division_tree, mean_val, std_val } = activeChart;
    const allKeys = data && data.length > 0 ? Object.keys(data[0]).filter(k => !k.startsWith('_')) : [];
    const yAxisKey = providedYAxis || allKeys.find(k => k !== xAxisKey && k !== 'name') || 'value';
    const numericKeys = allKeys.filter(k => k !== xAxisKey);

    // Add a user-selected desired chart type to the Bento Grid
    const addDesiredBentoCard = (chosenType = newBentoType) => {
      const targetMetric = numericKeys[(sub_charts.length) % Math.max(1, numericKeys.length)] || yAxisKey;
      const newCard = {
        title: `${targetMetric} by ${xAxisKey} (${chosenType.toUpperCase()})`,
        type: chosenType,
        xAxisKey,
        yAxisKey: targetMetric,
        spanFull: false,
        data: data
      };
      updateActiveChartAndSyncReport(prev => ({
        ...prev,
        selected_chart_types: ['bento'],
        sub_charts: [...(prev.sub_charts || []), newCard]
      }));
    };

    // Change the chart type or metric of any specific Bento card
    const updateBentoCardConfig = (idx, updates) => {
      updateActiveChartAndSyncReport(prev => {
        const updated = [...(prev.sub_charts || [])];
        if (updated[idx]) {
          const nextCard = { ...updated[idx], ...updates };
          nextCard.title = `${nextCard.yAxisKey} by ${nextCard.xAxisKey} (${String(nextCard.type).toUpperCase()})`;
          updated[idx] = nextCard;
        }
        return { ...prev, selected_chart_types: ['bento'], sub_charts: updated };
      });
    };

    // Move a Bento card Up/Left (-1) or Down/Right (+1) to rearrange layout
    const moveBentoCard = (idx, dir) => {
      updateActiveChartAndSyncReport(prev => {
        const updated = [...(prev.sub_charts || [])];
        const targetIdx = idx + dir;
        if (targetIdx < 0 || targetIdx >= updated.length) return prev;
        const temp = updated[idx];
        updated[idx] = updated[targetIdx];
        updated[targetIdx] = temp;
        return { ...prev, selected_chart_types: ['bento'], sub_charts: updated };
      });
    };

    // Swap any sub-card with the Primary Hero card
    const swapBentoWithPrimary = (idx) => {
      updateActiveChartAndSyncReport(prev => {
        const sub = prev.sub_charts?.[idx];
        if (!sub) return prev;
        const oldPrimaryAsSub = {
          title: `${prev.yAxisKey || yAxisKey} by ${prev.xAxisKey} (${String(prev.type).toUpperCase()})`,
          type: prev.type,
          xAxisKey: prev.xAxisKey,
          yAxisKey: prev.yAxisKey || yAxisKey,
          spanFull: false,
          data: prev.data
        };
        const updatedSubs = [...prev.sub_charts];
        updatedSubs[idx] = oldPrimaryAsSub;
        return {
          ...prev,
          type: sub.type,
          xAxisKey: sub.xAxisKey,
          yAxisKey: sub.yAxisKey,
          data: sub.data,
          selected_chart_types: ['bento'],
          sub_charts: updatedSubs
        };
      });
    };

    const removeBentoCard = (idx) => {
      updateActiveChartAndSyncReport(prev => ({
        ...prev,
        sub_charts: (prev.sub_charts || []).filter((_, i) => i !== idx)
      }));
    };

    return (
      <div className="w-full h-full flex flex-col">
        {/* TOP BI CONTROL BAR */}
        {rawType !== 'kpi_only' && data && data.length > 0 && (
          <div className="flex flex-wrap items-center justify-between gap-2 mb-3 px-1 shrink-0">
            <div className="flex flex-wrap items-center gap-2">
              <div className="flex items-center bg-slate-950 border border-slate-800 rounded-lg p-0.5">
                {[
                  { id: 'single', label: 'Single Focus' },
                  { id: 'bento', label: 'Bento Studio' },
                  { id: 'tree', label: 'Division Tree' }
                ].map(m => (
                  <button
                    key={m.id}
                    onClick={() => {
                      setDashboardMode(m.id);
                      if (m.id === 'bento') {
                        updateActiveChartAndSyncReport(prev => ({
                          ...prev,
                          selected_chart_types: ['bento']
                        }));
                      }
                    }}
                    className={`px-2.5 py-1 rounded-md text-[10px] font-bold uppercase tracking-wider transition-all ${
                      dashboardMode === m.id ? 'bg-emerald-600 text-white shadow' : 'text-slate-400 hover:text-slate-200'
                    }`}
                  >
                    {m.label}
                  </button>
                ))}
              </div>

              {/* DESIRED CHART PICKER FOR BENTO STUDIO */}
              {dashboardMode === 'bento' && (
                <div className="flex items-center gap-1 bg-slate-950 border border-cyan-800/60 rounded-lg px-2 py-0.5">
                  <span className="text-[9px] font-mono uppercase text-slate-400">New Card:</span>
                  <select
                    value={newBentoType}
                    onChange={(e) => setNewBentoType(e.target.value)}
                    className="bg-slate-900 border border-slate-700 text-cyan-300 text-[9.5px] font-mono uppercase rounded px-1.5 py-0.5 outline-none cursor-pointer"
                  >
                    {['pie', 'radar', 'bar', 'composed', 'line', 'area', 'treemap', 'scatter'].map(opt => (
                      <option key={opt} value={opt}>{opt.toUpperCase()}</option>
                    ))}
                  </select>
                  <button
                    onClick={() => addDesiredBentoCard(newBentoType)}
                    className="px-2 py-0.5 rounded bg-cyan-600 hover:bg-cyan-500 text-white text-[9.5px] font-bold uppercase tracking-wider transition-all"
                    title="Add this desired chart type to the Bento Grid"
                  >
                    + Add Chart
                  </button>
                </div>
              )}

              <button
                onClick={() => setShowPredictiveOverlay(!showPredictiveOverlay)}
                className={`px-2.5 py-1 rounded-lg border text-[10px] font-bold uppercase tracking-wider transition-all ${
                  showPredictiveOverlay ? 'bg-amber-950/40 border-amber-700/60 text-amber-300' : 'bg-slate-950 border-slate-800 text-slate-500'
                }`}
              >
                📈 Predictive {showPredictiveOverlay ? 'ON' : 'OFF'}
              </button>
            </div>

            {/* 8-CHART TYPE SWITCHER FOR HERO CHART */}
            <div className="flex flex-wrap items-center gap-1 bg-slate-950 border border-slate-800 rounded-lg p-1">
              {['bar', 'composed', 'line', 'area', 'pie', 'radar', 'treemap', 'scatter'].map(t => (
                <button
                  key={t}
                  onClick={() => {
                    if (dashboardMode === 'tree') setDashboardMode('single');
                    updateActiveChartAndSyncReport(prev => ({
                      ...prev,
                      type: t,
                      selected_chart_types: dashboardMode === 'bento' ? ['bento'] : [t]
                    }));
                  }}
                  className={`px-2 py-1 rounded text-[9.5px] font-bold uppercase tracking-wider transition-all ${
                    rawType === t && dashboardMode !== 'tree' ? 'bg-cyan-600 text-white shadow' : 'text-slate-400 hover:text-slate-200 hover:bg-slate-900'
                  }`}
                >
                  {t}
                </button>
              ))}
            </div>
          </div>
        )}

        {/* INTERACTIVE CROSS-FILTER & AI DRILL-DOWN BANNER */}
        {activeCrossFilter && (
          <div className="mb-3 px-3 py-2 rounded-xl bg-cyan-950/40 border border-cyan-700/60 flex items-center justify-between animate-in fade-in">
            <div className="flex items-center gap-2 text-xs text-cyan-200">
              <Filter className="w-3.5 h-3.5 text-cyan-400" />
              <span>Cross-Filter Active: <strong>{activeCrossFilter.key} = "{activeCrossFilter.val}"</strong></span>
            </div>
            <div className="flex items-center gap-2">
              <button
                onClick={() => triggerAiDrillDown(activeCrossFilter.key, activeCrossFilter.val, activeCrossFilter.metric)}
                className="px-3 py-1 rounded-lg bg-cyan-600 hover:bg-cyan-500 text-white text-[10px] font-bold uppercase tracking-wider flex items-center gap-1 shadow"
              >
                <Sparkles className="w-3 h-3" /> AI Drill-Down into "{activeCrossFilter.val}"
              </button>
              <button
                onClick={() => setActiveCrossFilter(null)}
                className="px-2 py-1 rounded bg-slate-900 hover:bg-slate-800 text-slate-400 hover:text-white text-[10px] font-bold uppercase"
              >
                Clear
              </button>
            </div>
          </div>
        )}

        {/* KPI CARDS HEADER */}
        {kpis && kpis.length > 0 && (
          <div className="flex flex-wrap gap-3 mb-4 shrink-0 justify-center">
            {kpis.map((kpi, i) => (
              <div key={i} className="bg-slate-950/70 border border-slate-800 rounded-xl px-4 py-2.5 flex flex-col items-center shadow-lg min-w-[120px] max-w-[200px] shrink-0">
                <span className="text-[9px] uppercase tracking-widest text-slate-500 font-bold mb-0.5 truncate w-full text-center" title={kpi.label}>{kpi.label}</span>
                <span className="text-lg font-black text-cyan-400 font-mono tracking-tight truncate w-full text-center" title={kpi.value}>{kpi.value}</span>
              </div>
            ))}
            {showPredictiveOverlay && mean_val !== undefined && (
              <div className="bg-amber-950/20 border border-amber-800/40 rounded-xl px-3.5 py-2.5 flex flex-col items-center min-w-[120px]">
                <span className="text-[9px] uppercase tracking-widest text-amber-500/80 font-bold mb-0.5">Statistical Mean ± SD</span>
                <span className="text-sm font-bold text-amber-300 font-mono">{mean_val} <span className="text-[10px] text-amber-400/70">±{std_val || 0}</span></span>
              </div>
            )}
          </div>
        )}

        {/* CANVAS BODY: DIVISION TREE vs. RESIZABLE & REARRANGEABLE BENTO STUDIO vs. SINGLE FOCUS */}
        {rawType !== 'kpi_only' && data && (
          dashboardMode === 'tree' && division_tree ? (
            renderDivisionTree(division_tree)
          ) : dashboardMode === 'bento' ? (
            <div className="flex-1 min-h-0 grid grid-cols-1 lg:grid-cols-12 gap-4 overflow-y-auto pr-1 pb-4 items-start">
              {/* Primary Hero Card (Resizable Width Span: 4, 6, 8, or 12 cols + Resizable Height + Drag Handle) */}
              {(() => {
                const heroColSpan = activeChart.colSpan || (sub_charts.length > 0 ? 7 : 12);
                const heroHeight = activeChart.cardHeight || 340;
                const spanClassMap = {
                  4: 'lg:col-span-4',
                  6: 'lg:col-span-6',
                  7: 'lg:col-span-7',
                  8: 'lg:col-span-8',
                  12: 'lg:col-span-12'
                };
                const startHeroResize = (e) => {
                  e.preventDefault();
                  const startY = e.clientY;
                  const startH = heroHeight;
                  const onMove = (mv) => {
                    const nextH = Math.max(220, Math.min(680, startH + (mv.clientY - startY)));
                    updateActiveChartAndSyncReport(prev => ({ ...prev, cardHeight: nextH }));
                  };
                  const onUp = () => {
                    window.removeEventListener('mousemove', onMove);
                    window.removeEventListener('mouseup', onUp);
                  };
                  window.addEventListener('mousemove', onMove);
                  window.addEventListener('mouseup', onUp);
                };

                return (
                  <div
                    style={{ height: `${heroHeight}px` }}
                    className={`${spanClassMap[heroColSpan] || 'lg:col-span-7'} bg-slate-950/60 border border-cyan-900/50 rounded-xl p-3 flex flex-col relative transition-all shadow-lg`}
                  >
                    <div className="flex flex-wrap items-center justify-between gap-1.5 mb-2 pb-1.5 border-b border-slate-900 shrink-0">
                      <span className="text-[10px] font-mono uppercase tracking-widest text-cyan-400 font-bold truncate max-w-[200px]">
                        ★ Hero: {yAxisKey} by {xAxisKey} ({rawType.toUpperCase()})
                      </span>
                      <div className="flex flex-wrap items-center gap-1">
                        {numericKeys.length > 1 && (
                          <select
                            value={yAxisKey}
                            onChange={(e) => updateActiveChartAndSyncReport(prev => ({ ...prev, yAxisKey: e.target.value }))}
                            className="bg-slate-900 border border-slate-700 text-emerald-300 text-[9px] font-mono rounded px-1.5 py-0.5 outline-none cursor-pointer"
                            title="Switch Hero Metric"
                          >
                            {numericKeys.map(nk => <option key={nk} value={nk}>Metric: {nk}</option>)}
                          </select>
                        )}
                        {/* Hero Width Span Selector */}
                        <div className="flex items-center bg-slate-900 border border-slate-700 rounded p-0.5" title="Resize Hero Chart Width">
                          {[
                            { span: 4, lbl: '1/3' },
                            { span: 6, lbl: '1/2' },
                            { span: 8, lbl: '2/3' },
                            { span: 12, lbl: 'Full' }
                          ].map(sz => (
                            <button
                              key={sz.span}
                              onClick={() => updateActiveChartAndSyncReport(prev => ({ ...prev, colSpan: sz.span }))}
                              className={`px-1.5 py-0.5 rounded text-[8.5px] font-mono font-bold transition-colors ${
                                heroColSpan === sz.span ? 'bg-cyan-600 text-white' : 'text-slate-400 hover:text-slate-200'
                              }`}
                            >
                              {sz.lbl}
                            </button>
                          ))}
                        </div>
                        {/* Hero Height Stepper Buttons */}
                        <button
                          onClick={() => updateActiveChartAndSyncReport(prev => ({ ...prev, cardHeight: Math.max(220, (prev.cardHeight || 340) - 45) }))}
                          className="px-1.5 py-0.5 rounded bg-slate-900 hover:bg-slate-800 border border-slate-700 text-[9px] font-mono text-slate-300"
                          title="Decrease Chart Height"
                        >
                          H-
                        </button>
                        <button
                          onClick={() => updateActiveChartAndSyncReport(prev => ({ ...prev, cardHeight: Math.min(680, (prev.cardHeight || 340) + 45) }))}
                          className="px-1.5 py-0.5 rounded bg-slate-900 hover:bg-slate-800 border border-slate-700 text-[9px] font-mono text-slate-300"
                          title="Increase Chart Height"
                        >
                          H+
                        </button>
                      </div>
                    </div>
                    <div className="flex-1 min-h-0">
                      {renderSingleChartCanvas(activeChart, false)}
                    </div>
                    {/* Bottom-Right Drag-to-Resize Corner Handle */}
                    <div
                      onMouseDown={startHeroResize}
                      className="absolute bottom-1 right-1 w-4 h-4 cursor-ns-resize flex items-center justify-center text-[10px] text-slate-500 hover:text-cyan-400 select-none"
                      title="Drag up/down to resize chart height"
                    >
                      ↘
                    </div>
                  </div>
                );
              })()}

              {/* Resizable & Rearrangeable Bento Sub-Cards (Direct children of the 12-column grid!) */}
              {sub_charts.map((sc, sIdx) => {
                const cardSpan = sc.colSpan || (sub_charts.length === 1 ? 5 : 6);
                const cardHeight = sc.cardHeight || 260;
                const subSpanMap = {
                  4: 'lg:col-span-4',
                  5: 'lg:col-span-5',
                  6: 'lg:col-span-6',
                  8: 'lg:col-span-8',
                  12: 'lg:col-span-12'
                };
                const startSubResize = (e) => {
                  e.preventDefault();
                  const startY = e.clientY;
                  const startH = cardHeight;
                  const onMove = (mv) => {
                    const nextH = Math.max(185, Math.min(650, startH + (mv.clientY - startY)));
                    updateBentoCardConfig(sIdx, { cardHeight: nextH });
                  };
                  const onUp = () => {
                    window.removeEventListener('mousemove', onMove);
                    window.removeEventListener('mouseup', onUp);
                  };
                  window.addEventListener('mousemove', onMove);
                  window.addEventListener('mouseup', onUp);
                };

                return (
                  <div
                    key={sIdx}
                    style={{ height: `${cardHeight}px` }}
                    className={`${subSpanMap[cardSpan] || 'lg:col-span-6'} bg-slate-950/60 border border-slate-800/80 hover:border-slate-700 rounded-xl p-3 flex flex-col relative transition-all shadow-md`}
                  >
                    <div className="flex flex-wrap items-center justify-between gap-1 mb-1.5 pb-1 border-b border-slate-900 shrink-0">
                      <span className="text-[10px] font-mono uppercase tracking-wider text-emerald-400 font-bold truncate max-w-[125px]" title={sc.title}>
                        #{sIdx + 1} {sc.title || sc.yAxisKey}
                      </span>
                      <div className="flex flex-wrap items-center gap-1">
                        {/* Per-Card Chart Type Selector */}
                        <select
                          value={String(sc.type || 'pie').toLowerCase()}
                          onChange={(e) => updateBentoCardConfig(sIdx, { type: e.target.value })}
                          className="bg-slate-900 border border-slate-700 text-cyan-300 text-[9px] font-mono uppercase rounded px-1 py-0.5 outline-none cursor-pointer"
                          title="Change this card's chart type"
                        >
                          {['bar', 'composed', 'line', 'area', 'pie', 'radar', 'treemap', 'scatter'].map(opt => (
                            <option key={opt} value={opt}>{opt.toUpperCase()}</option>
                          ))}
                        </select>
                        {/* Per-Card Metric Selector */}
                        {numericKeys.length > 1 && (
                          <select
                            value={sc.yAxisKey || yAxisKey}
                            onChange={(e) => updateBentoCardConfig(sIdx, { yAxisKey: e.target.value })}
                            className="bg-slate-900 border border-slate-700 text-emerald-300 text-[9px] font-mono rounded px-1 py-0.5 outline-none cursor-pointer max-w-[80px]"
                            title="Change this card's metric"
                          >
                            {numericKeys.map(nk => <option key={nk} value={nk}>{nk}</option>)}
                          </select>
                        )}
                        {/* Per-Card Width Span Selector (1/3, 1/2, 2/3, Full) */}
                        <div className="flex items-center bg-slate-900 border border-slate-700 rounded p-0.5" title="Resize Card Width">
                          {[
                            { span: 4, lbl: '1/3' },
                            { span: 6, lbl: '1/2' },
                            { span: 8, lbl: '2/3' },
                            { span: 12, lbl: 'Full' }
                          ].map(sz => (
                            <button
                              key={sz.span}
                              onClick={() => updateBentoCardConfig(sIdx, { colSpan: sz.span })}
                              className={`px-1 py-0.5 rounded text-[8px] font-mono font-bold transition-colors ${
                                cardSpan === sz.span ? 'bg-emerald-600 text-white' : 'text-slate-400 hover:text-slate-200'
                              }`}
                            >
                              {sz.lbl}
                            </button>
                          ))}
                        </div>
                        {/* Per-Card Height Stepper Buttons */}
                        <button
                          onClick={() => updateBentoCardConfig(sIdx, { cardHeight: Math.max(185, cardHeight - 40) })}
                          className="px-1 py-0.5 rounded bg-slate-900 hover:bg-slate-800 border border-slate-700 text-[8.5px] font-mono text-slate-300"
                          title="Decrease Card Height"
                        >
                          H-
                        </button>
                        <button
                          onClick={() => updateBentoCardConfig(sIdx, { cardHeight: Math.min(650, cardHeight + 40) })}
                          className="px-1 py-0.5 rounded bg-slate-900 hover:bg-slate-800 border border-slate-700 text-[8.5px] font-mono text-slate-300"
                          title="Increase Card Height"
                        >
                          H+
                        </button>
                        {/* Move Left/Up & Right/Down Buttons */}
                        <button
                          onClick={() => moveBentoCard(sIdx, -1)}
                          disabled={sIdx === 0}
                          className="px-1.5 py-0.5 rounded bg-slate-900 hover:bg-slate-800 disabled:opacity-30 border border-slate-700 text-[9px] text-slate-300"
                          title="Move Card Earlier"
                        >
                          ←
                        </button>
                        <button
                          onClick={() => moveBentoCard(sIdx, 1)}
                          disabled={sIdx === sub_charts.length - 1}
                          className="px-1.5 py-0.5 rounded bg-slate-900 hover:bg-slate-800 disabled:opacity-30 border border-slate-700 text-[9px] text-slate-300"
                          title="Move Card Later"
                        >
                          →
                        </button>
                        <button
                          onClick={() => swapBentoWithPrimary(sIdx)}
                          className="px-1.5 py-0.5 rounded bg-slate-900 hover:bg-cyan-950 border border-slate-700 text-[9px] text-slate-300 hover:text-cyan-300 font-mono"
                          title="Swap position with Main Hero Chart"
                        >
                          ⇄ Hero
                        </button>
                        <button
                          onClick={() => removeBentoCard(sIdx)}
                          className="px-1.5 py-0.5 rounded bg-slate-900 hover:bg-red-950 border border-slate-800 text-[9px] text-slate-500 hover:text-red-400"
                          title="Remove Card"
                        >
                          ✕
                        </button>
                      </div>
                    </div>
                    <div className="flex-1 min-h-0">
                      {renderSingleChartCanvas(sc, cardHeight < 240)}
                    </div>
                    {/* Bottom-Right Drag-to-Resize Handle */}
                    <div
                      onMouseDown={startSubResize}
                      className="absolute bottom-1 right-1 w-4 h-4 cursor-ns-resize flex items-center justify-center text-[10px] text-slate-500 hover:text-emerald-400 select-none"
                      title="Drag up/down to resize card height"
                    >
                      ↘
                    </div>
                  </div>
                );
              })}
            </div>
          ) : (
            <div className="flex-1 min-h-0 w-full flex flex-col">
              <div className="text-[10px] font-mono text-slate-500 mb-1 px-2 flex justify-between">
                <span>Active Metric: <strong className="text-cyan-400">{yAxisKey}</strong> by <strong className="text-slate-300">{xAxisKey}</strong></span>
                <span>💡 Click any chart element to cross-filter or trigger AI Drill-Down</span>
              </div>
              <div className="flex-1 min-h-0 w-full">
                {renderSingleChartCanvas(activeChart, false)}
              </div>
            </div>
          )
        )}
      </div>
    );
  };

  return (
    <div className="flex h-screen w-full bg-slate-950 text-slate-200 overflow-hidden font-sans relative selection:bg-cyan-900/50">
      {!isSidebarOpen && !isCanvasMaximized && !isChatMaximized && (
        <button
          onClick={() => setIsSidebarOpen(true)}
          className="absolute top-1/2 left-0 -translate-y-1/2 z-50 bg-slate-900/90 backdrop-blur-md border border-l-0 border-slate-700 hover:border-cyan-500 text-slate-400 hover:text-cyan-400 px-2 py-8 rounded-r-xl shadow-[5px_0_20px_rgba(0,0,0,0.6)] transition-all flex flex-col items-center gap-3 group animate-in slide-in-from-left-4"
        >
          <Database className="w-5 h-5 group-hover:scale-110 transition-transform" />
          <span style={{ writingMode: 'vertical-rl' }} className="text-[10px] font-bold uppercase tracking-widest rotate-180">Data Assets</span>
        </button>
      )}
      {!isChatOpen && !isCanvasMaximized && (
        <button
          onClick={() => setIsChatOpen(true)}
          className="absolute top-1/2 right-0 -translate-y-1/2 z-50 bg-slate-900/90 backdrop-blur-md border border-r-0 border-slate-700 hover:border-cyan-500 text-slate-400 hover:text-cyan-400 px-2 py-8 rounded-l-xl shadow-[-5px_0_20px_rgba(0,0,0,0.6)] transition-all flex flex-col items-center gap-3 group animate-in slide-in-from-right-4"
        >
          <span style={{ writingMode: 'vertical-rl' }} className="text-[10px] font-bold uppercase tracking-widest">AI Analyst</span>
          <ChartIcon className="w-5 h-5 group-hover:scale-110 transition-transform" />
        </button>
      )}
      {/* --- FLOATING TOAST NOTIFICATIONS --- */}
      <div className="fixed top-6 left-1/2 -translate-x-1/2 z-[999] flex flex-col gap-2 pointer-events-none">
        {toasts.map(t => (
          <div key={t.id} className={`px-4 py-2.5 rounded-lg shadow-[0_0_15px_rgba(0,0,0,0.5)] border text-xs font-bold animate-in slide-in-from-top-4 fade-in duration-300 flex items-center gap-2 ${
            t.type === 'success' ? 'bg-emerald-950/90 border-emerald-800 text-emerald-400' :
            t.type === 'error' ? 'bg-red-950/90 border-red-800 text-red-400' :
            'bg-slate-900/90 border-slate-700 text-cyan-400'
          }`}>
            {t.type === 'success' && <CheckCircle className="w-4 h-4" />}
            {t.type === 'error' && <XCircle className="w-4 h-4" />}
            {t.type === 'info' && <RefreshCw className="w-4 h-4 animate-spin" />}
            {t.msg}
          </div>
        ))}
      </div>
      {/* --- FORENSIC AUDIT MODAL --- */}
      {showAuditModal && auditData && (
        <div className="absolute inset-0 z-[100] bg-slate-950/80 backdrop-blur-md flex items-center justify-center p-6">
          <div className="bg-slate-900 border border-slate-800 rounded-xl shadow-[0_0_40px_rgba(0,0,0,0.5)] w-full max-w-4xl flex flex-col overflow-hidden max-h-[90vh]">
            <div className="p-5 border-b border-slate-800 flex items-center justify-between">
              <div>
                <h3 className="text-lg font-bold text-slate-100 tracking-tight flex items-center gap-2"><ShieldAlert className="w-5 h-5 text-cyan-400" /> Forensic Lineage & Report</h3>
                <p className="text-xs text-slate-400 mt-1 font-mono">{auditData.filename}</p>
              </div>
              <div className="flex items-center gap-3">
                {/* NEW JSON DOWNLOAD BUTTON */}
                <a href={`http://127.0.0.1:5000/api/download-audit?file=${auditData.filename}`} download className="px-3 py-1.5 bg-slate-800 hover:bg-slate-700 border border-slate-700 rounded-lg text-xs font-semibold text-emerald-400 transition-colors flex items-center gap-2">
                  <Database className="w-3.5 h-3.5" /> Raw JSON
                </a>
                <a href={`http://127.0.0.1:5000/api/download-report?file=${auditData.filename}`} download className="px-3 py-1.5 bg-slate-800 hover:bg-slate-700 border border-slate-700 rounded-lg text-xs font-semibold text-cyan-300 transition-colors flex items-center gap-2">
                  <FileText className="w-3.5 h-3.5" /> DL Report (.md)
                </a>
                <button onClick={() => setShowAuditModal(false)} className="text-slate-500 hover:text-white transition-colors ml-2"><XCircle className="w-6 h-6" /></button>
              </div>
            </div>

            <div className="px-5 pt-4 pb-0">
              <div className="bg-cyan-950/20 border border-cyan-900/50 rounded-lg p-4 flex gap-4 items-start shadow-inner">
                <div className={`p-2 rounded-full bg-cyan-900/40 border border-cyan-700/50 shrink-0 ${isSummarizing ? 'animate-pulse' : ''}`}>
                  <ChartIcon className="w-5 h-5 text-cyan-400" />
                </div>
                <div className="flex-1">
                  <h4 className="text-[11px] font-bold text-cyan-500 uppercase tracking-widest mb-1">AI Observer Summary</h4>
                  <p className="text-sm text-slate-300 leading-relaxed">{isSummarizing ? "Scanning forensics..." : `"${forensicSummary || "Analysis complete."}"`}</p>
                </div>
              </div>
              {/* SAFE VISUAL DATA LINEAGE PIPELINE */}
              <div className="mt-3 bg-slate-950 border border-slate-800 rounded-lg p-3 flex items-center justify-between gap-2 overflow-x-auto text-[10px] font-mono">
                <div className="px-2.5 py-1.5 rounded bg-slate-900 border border-slate-800 text-slate-300 shrink-0">
                  <span className="text-slate-500 block text-[8px] uppercase">1. Raw Source</span>
                  <strong className="text-cyan-400">{auditData?.filename || "Dataset"}</strong>
                </div>
                <span className="text-slate-600">→</span>
                <div className="px-2.5 py-1.5 rounded bg-slate-900 border border-slate-800 text-slate-300 shrink-0">
                  <span className="text-slate-500 block text-[8px] uppercase">2. Defensive Armor</span>
                  <strong className="text-emerald-400">Encoding & ID Lock</strong>
                </div>
                <span className="text-slate-600">→</span>
                <div className="px-2.5 py-1.5 rounded bg-slate-900 border border-cyan-900/60 text-slate-200 shrink-0">
                  <span className="text-cyan-400 block text-[8px] uppercase">3. Verified DSL</span>
                  <strong>{(auditData?.audit_trail || []).filter(a => a && a.status === 'Success').length} Actions</strong>
                </div>
                <span className="text-slate-600">→</span>
                <div className="px-2.5 py-1.5 rounded bg-slate-900 border border-orange-900/50 text-orange-300 shrink-0">
                  <span className="text-orange-400 block text-[8px] uppercase">4. Quarantine Vault</span>
                  <strong>{auditData?.quarantine_count || 0} Isolated</strong>
                </div>
                <span className="text-slate-600">→</span>
                <div className="px-2.5 py-1.5 rounded bg-slate-900 border border-emerald-900/60 text-emerald-300 shrink-0">
                  <span className="text-emerald-400 block text-[8px] uppercase">5. BI Ready</span>
                  <strong>Sanitized</strong>
                </div>
              </div>
            </div>

            <div className="flex flex-1 min-h-0">
              <div className="w-1/2 p-5 overflow-y-auto border-r border-slate-800 bg-slate-950/50 space-y-6">
                {auditData.quarantine_count > 0 && (
                  <div className="bg-orange-950/20 border border-orange-900/50 rounded-lg p-4 flex items-center justify-between">
                    <div>
                      <h4 className="text-sm font-bold text-orange-400 flex items-center gap-2"><ShieldAlert className="w-4 h-4" /> Data Quarantined</h4>
                      <p className="text-xs text-orange-300/60 mt-1">{auditData.quarantine_count} invalid records isolated.</p>
                    </div>
                    <button onClick={() => { setShowAuditModal(false); openGridWindow(auditData.quarantine_file); }} className="px-3 py-1.5 bg-orange-900/40 border border-orange-800/60 text-orange-300 text-xs font-semibold rounded flex gap-1"><Eye className="w-3.5 h-3.5" /> Grid</button>
                  </div>
                )}
                <div>
                  <h4 className="text-[10px] font-bold text-slate-500 uppercase tracking-widest mb-3 border-b border-slate-800 pb-1">Raw JSON Audit Trail</h4>
                  <pre className="bg-slate-900 border border-slate-800 p-3 rounded-lg text-[10px] text-emerald-400 font-mono overflow-x-auto whitespace-pre-wrap">
                    {auditData.audit_trail.length === 0 ? "No transformations recorded." : JSON.stringify(auditData.audit_trail, null, 2)}
                  </pre>
                </div>
              </div>
              <div className="w-1/2 p-5 overflow-y-auto bg-slate-900/30">
                <h4 className="text-[10px] font-bold text-slate-500 uppercase tracking-widest mb-3 border-b border-slate-800 pb-1">Data Quality Report Output (.md)</h4>
                <div className="bg-slate-950 border border-slate-800 p-4 rounded-lg text-xs text-slate-300 font-mono">
                  <pre className="whitespace-pre-wrap font-mono text-[10px] leading-relaxed text-slate-300">{auditData.report_markdown || "Report text will appear here."}</pre>
                </div>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* --- HITL SAFETY GATE MODAL --- */}
      {showHitlModal && (
        <div className="absolute inset-0 z-[100] bg-slate-950/80 backdrop-blur-md flex items-center justify-center p-6">
          <div className="bg-slate-900 border border-slate-800 rounded-xl shadow-2xl w-full max-w-3xl flex flex-col overflow-hidden">
            <div className="p-5 border-b border-slate-800 flex items-center justify-between">
              <div className="flex items-center gap-2">
                <AlertCircle className="w-5 h-5 text-amber-500" />
                <h3 className="font-bold text-slate-100 text-lg">AI Safety Gate</h3>
              </div>
              <span className="text-xs font-mono text-slate-400 bg-slate-950 px-2 py-1 rounded border border-slate-800">{activeHitlFile}</span>
            </div>

            <div className="p-5 overflow-y-auto max-h-[60vh] space-y-4">
              <p className="text-sm text-slate-400 mb-2">The AI requires authorization for the following structural actions.</p>
              {hitlActions.map((action, idx) => (
                 <div key={idx} className={`p-4 rounded-xl border transition-all ${action.decision === 'reject' ? 'border-red-900/30 bg-red-950/10 opacity-50' : action.decision === 'approve' ? 'border-emerald-900/50 bg-emerald-950/10' : 'border-slate-800 bg-slate-900/50'}`}>
                   <div className="flex items-start justify-between mb-3">
                     <div className="pr-4 flex-1">
                       <div className="flex items-center gap-2 mb-1">
                         <h4 className="text-sm font-bold text-cyan-400">{action.action}</h4>
                         <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-slate-950 border border-slate-800 text-slate-300">
                           Target: <strong className="text-white">{action.col || action.target_col || 'Entire Dataset'}</strong>
                         </span>
                       </div>

                       {/* Plain-English Explanation for EVERY Action */}
                       {action.hitl_question ? (
                         <p className="text-xs text-cyan-300/90 italic mb-2 border-l-2 border-cyan-700 pl-2.5 py-0.5">
                           "{action.hitl_question}"
                         </p>
                       ) : (
                         <p className="text-xs text-slate-300 mb-2 leading-relaxed border-l-2 border-slate-700 pl-2.5">
                           {describeHitlAction(action)}
                         </p>
                       )}

                       {/* Visual Parameter Badges & Universal Missing-Parameter Warnings */}
                       <div className="mt-2 text-[11px] text-slate-400 space-y-1.5">
                         {/* 1. Custom Pandas Script Code or Missing Warning */}
                         {action.action === 'custom_pandas_script' && (
                           action.pandas_code ? (
                             <div className="bg-slate-950 border border-amber-900/50 rounded-lg px-3 py-2 font-mono text-[10px] text-amber-300 overflow-x-auto">
                               <span className="text-slate-500 uppercase font-bold mr-2">Python Execution:</span>
                               <code>{action.pandas_code}</code>
                             </div>
                           ) : (
                             <div className="bg-red-950/30 border border-red-800/50 rounded-lg px-3 py-1.5 font-mono text-[10px] text-red-400">
                               ⚠️ Incomplete AI Action: Missing required 'pandas_code' parameter. Please Reject.
                             </div>
                           )
                         )}

                         {/* 2. Canonicalize Mapping Badges or Missing Warning */}
                         {action.action === 'canonicalize' && (
                           action.mapping && typeof action.mapping === 'object' && Object.keys(action.mapping).length > 0 ? (
                             <div className="bg-slate-950 border border-slate-800 rounded-lg p-2.5">
                               <span className="text-[9px] text-slate-500 uppercase font-bold tracking-wider block mb-1.5">Value Transformations (Before ➔ After):</span>
                               <div className="flex flex-wrap gap-1.5">
                                 {Object.entries(action.mapping).map(([k, v], mIdx) => (
                                   <span key={mIdx} className="px-2 py-0.5 rounded bg-slate-900 border border-slate-700 font-mono text-[10px] text-slate-300">
                                     "{k}" <span className="text-cyan-400 mx-1">➔</span> <strong className="text-emerald-400">"{String(v)}"</strong>
                                   </span>
                                 ))}
                               </div>
                             </div>
                           ) : (
                             <div className="bg-red-950/30 border border-red-800/50 rounded-lg px-3 py-1.5 font-mono text-[10px] text-red-400">
                               ⚠️ Incomplete AI Action: Missing required 'mapping' dictionary for canonicalize. Please Reject.
                             </div>
                           )
                         )}

                         {/* 3. Replace Value Badge or Missing Warning */}
                         {action.action === 'replace_value' && (
                           (action.old_val !== undefined && action.new_val !== undefined) ? (
                             <div className="inline-block px-2.5 py-1 rounded bg-slate-950 border border-slate-800 font-mono text-[10px] text-slate-300">
                               Replace: "{String(action.old_val)}" <span className="text-cyan-400 mx-1">➔</span> <strong className="text-emerald-400">"{String(action.new_val)}"</strong>
                             </div>
                           ) : (
                             <div className="bg-red-950/30 border border-red-800/50 rounded-lg px-3 py-1.5 font-mono text-[10px] text-red-400">
                               ⚠️ Incomplete AI Action: Missing required 'old_val' / 'new_val' parameters. Please Reject.
                             </div>
                           )
                         )}

                         {/* 4. Rename Column Badge or Missing Warning */}
                         {action.action === 'rename_col' && (
                           action.new_name ? (
                             <div className="inline-block px-2.5 py-1 rounded bg-slate-950 border border-slate-800 font-mono text-[10px] text-slate-300">
                               Header: "{action.col}" <span className="text-cyan-400 mx-1">➔</span> <strong className="text-emerald-400">"{action.new_name}"</strong>
                             </div>
                           ) : (
                             <div className="bg-red-950/30 border border-red-800/50 rounded-lg px-3 py-1.5 font-mono text-[10px] text-red-400">
                               ⚠️ Incomplete AI Action: Missing required 'new_name' parameter for rename_col. Please Reject.
                             </div>
                           )
                         )}

                         {/* 5. Fill Null Value Badge or Missing Warning */}
                         {action.action === 'fill_null_value' && (
                           (action.value !== undefined || action.fill_val !== undefined) ? (
                             <div className="inline-block px-2.5 py-1 rounded bg-slate-950 border border-slate-800 font-mono text-[10px] text-slate-300">
                               NULL <span className="text-cyan-400 mx-1">➔</span> <strong className="text-emerald-400">"{String(action.value ?? action.fill_val)}"</strong>
                             </div>
                           ) : (
                             <div className="bg-red-950/30 border border-red-800/50 rounded-lg px-3 py-1.5 font-mono text-[10px] text-red-400">
                               ⚠️ Incomplete AI Action: Missing required 'value' parameter for fill_null_value (will default to "Unknown").
                             </div>
                           )
                         )}

                         {/* 6. Cohort Imputation Grouping Badge or Missing Warning */}
                         {(action.action === 'fill_null_cohort_median' || action.action === 'fill_null_cohort_mean') && (
                           action.groupby_cols ? (
                             <p className="text-[10px] text-cyan-300 font-mono">Cohort Grouping: <strong>{Array.isArray(action.groupby_cols) ? action.groupby_cols.join(', ') : action.groupby_cols}</strong></p>
                           ) : (
                             <div className="bg-red-950/30 border border-red-800/50 rounded-lg px-3 py-1.5 font-mono text-[10px] text-red-400">
                               ⚠️ Incomplete AI Action: Missing required 'groupby_cols' parameter. Please Reject.
                             </div>
                           )
                         )}

                         {/* 7. Additional Optional/Required Context Parameters */}
                         {action.source_col && (
                           <p className="text-[10px] text-cyan-300 font-mono">Reference Source Column: <strong>{action.source_col}</strong></p>
                         )}
                         {action.condition && (
                           <p className="text-[10px] text-amber-400 font-mono">Rule Condition: <strong>{action.condition}</strong></p>
                         )}
                         {(action.left_on || action.right_on) && (
                           <p className="text-[10px] text-cyan-300 font-mono">Join Keys: <strong>{action.left_on} = {action.right_on}</strong> (File: {action.target_file || action.right_file})</p>
                         )}
                       </div>
                     </div>
                     <div className="flex gap-2 shrink-0">
                       <button onClick={() => { const up = [...hitlActions]; up[idx].decision = 'reject'; setHitlActions(up); }} className={`px-4 py-2 rounded-lg text-xs font-bold transition-all ${action.decision === 'reject' ? 'bg-red-500/20 text-red-400 border border-red-500/50 shadow-[0_0_10px_rgba(239,68,68,0.2)]' : 'text-slate-400 border border-slate-700 hover:bg-slate-800'}`}>Reject</button>
                      <button onClick={() => { const up = [...hitlActions]; up[idx].decision = 'approve'; setHitlActions(up); }} className={`px-4 py-2 rounded-lg text-xs font-bold transition-all ${action.decision === 'approve' ? 'bg-emerald-500/20 text-emerald-400 border border-emerald-500/50 shadow-[0_0_10px_rgba(16,185,129,0.2)]' : 'text-slate-400 border border-slate-700 hover:bg-slate-800'}`}>Approve</button>
                     </div>
                   </div>

                   <div className="flex flex-col gap-3 mt-4 pt-4 border-t border-slate-800/50">
                     {action.options && (
                       <div className="flex flex-wrap gap-2">
                         {action.options.map((opt, oIdx) => {

                           const optText = typeof opt === 'object' ? (opt.label || opt.action || JSON.stringify(opt)) : String(opt);
                           return (
                             <button key={oIdx} onClick={() => {
                               const up = [...hitlActions]; up[idx].feedback = optText; up[idx].decision = 'revise'; setHitlActions(up);
                             }} className={`text-left text-[11px] font-medium border px-3 py-2 rounded transition-all ${action.feedback === optText ? 'bg-cyan-900/30 border-cyan-500 text-cyan-300' : 'bg-slate-950 border-slate-800 hover:border-cyan-700 text-slate-400'}`}>
                               {optText}
                             </button>
                           );
                         })}
                       </div>
                     )}

                     <div className="relative mt-1">
                       <input
                         type="text"
                         placeholder="Or type custom instructions here to steer the Swarm..."
                         value={action.feedback || ''}
                         onChange={(e) => {
                           const updated = [...hitlActions];
                           updated[idx].feedback = e.target.value;
                           updated[idx].decision = e.target.value.trim() !== '' ? 'revise' : null;
                           setHitlActions(updated);
                         }}
                         className={`w-full bg-slate-950/80 border rounded-lg pl-3 pr-24 py-2.5 text-xs text-slate-200 focus:outline-none transition-colors ${action.decision === 'revise' ? 'border-cyan-600 shadow-[0_0_10px_rgba(8,145,178,0.2)]' : 'border-slate-700 focus:border-cyan-500'}`}
                       />
                       {action.decision === 'revise' && <span className="absolute right-3 top-3 text-[9px] uppercase font-bold text-cyan-500 tracking-wider">Sending to Swarm</span>}
                     </div>
                   </div>
                 </div>
              ))}
            </div>
            <div className="p-4 border-t border-slate-800 bg-slate-900/50 flex justify-end gap-3">
              <button onClick={() => setShowHitlModal(false)} className="px-5 py-2 rounded-lg text-sm text-slate-400 hover:text-white transition-colors">Cancel</button>
              <button onClick={submitHitlReview} disabled={isSubmittingHitl} className="px-6 py-2 rounded-lg text-sm bg-cyan-600 hover:bg-cyan-500 text-white font-bold transition-all shadow-[0_0_15px_rgba(8,145,178,0.3)]">
                {isSubmittingHitl ? 'Executing...' : 'Confirm'}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* ==================================================================== */}
      {/* --- DYNAMIC WINDOW MANAGER (REPLACES THE OLD EDITOR MODAL) --- */}
      {/* ==================================================================== */}

      {openWindows.some(w => !w.isMinimized) && (
        <div className="absolute inset-0 z-40 bg-slate-950/60 backdrop-blur-sm pointer-events-none flex p-4 gap-4 overflow-hidden">
          {openWindows.map(win => {
            if (win.isMinimized) return null; // Minimized windows hide from the grid area

            return (
              <div key={win.id} className="flex-1 bg-slate-900 border border-slate-800 rounded-xl shadow-2xl flex flex-col overflow-hidden pointer-events-auto transition-all relative">

                {/* 1. EXECUTIVE HEADER */}
                <div className="p-3 border-b border-slate-800 bg-slate-900/90 flex items-center justify-between shrink-0">
                  <div className="flex items-center gap-3">
                    <Database className="w-4 h-4 text-cyan-400" />
                    <div>
                      <h3 className="font-bold text-slate-200 text-sm tracking-tight leading-none">{win.filename}</h3>
                      <span className="text-[9px] text-slate-500 uppercase tracking-widest">Agentic Grid Copilot</span>
                    </div>
                  </div>

                  <div className="flex items-center gap-2">
                    <button onClick={() => undoLastAction(win.id, win.filename)} disabled={win.isProcessing} className="p-1.5 rounded-md bg-slate-950 border border-slate-800 text-slate-400 hover:text-slate-200 hover:bg-slate-800 transition-colors" title="Undo Last Command">
                      <Undo2 className="w-3.5 h-3.5" />
                    </button>

                    {win.score && (
                      <div className={`px-3 py-1 rounded-md border flex items-center gap-1.5 ${win.score.final_score >= 90 ? 'bg-emerald-950/20 border-emerald-900/50 text-emerald-400' : 'bg-orange-950/20 border-orange-900/50 text-orange-400'}`}>
                        <span className="text-[9px] uppercase tracking-wider font-bold">Score:</span>
                        <span className="font-mono text-xs">{win.score.final_score.toFixed(1)}</span>
                      </div>
                    )}

                    <button onClick={() => finalizeEdits(win.id, win.filename, win.score)} disabled={!win.score || win.score.final_score < 90} className="bg-cyan-600 hover:bg-cyan-500 disabled:opacity-20 disabled:hover:bg-cyan-600 text-white px-4 py-1 rounded-md text-[10px] uppercase tracking-wider font-bold transition-colors ml-2">
                      Finalize
                    </button>

                    <div className="w-px h-4 bg-slate-800 mx-1"></div>
                    <button onClick={() => toggleMinimize(win.id)} className="text-slate-500 hover:text-slate-300 transition-colors p-1"><Minimize2 className="w-4 h-4" /></button>
                    <button onClick={() => closeWindow(win.id)} className="text-slate-500 hover:text-red-400 transition-colors p-1"><XCircle className="w-4 h-4" /></button>
                  </div>
                </div>

                {/* 2. COPILOT COMMAND CENTER (REPLACES BULK ACTION FORM) */}
                <div className="bg-slate-950 p-4 border-b border-slate-800 shrink-0 flex flex-col gap-3">

                  {/* Diagnostic Briefing */}
                  <div className="flex gap-3 items-start">
                    <div className={`p-1.5 rounded-full bg-cyan-900/30 border border-cyan-800/50 mt-0.5 ${win.isProcessing ? 'animate-pulse' : ''}`}>
                      <Sparkles className="w-3.5 h-3.5 text-cyan-400" />
                    </div>
                    <div className="flex-1">
                      <p className="text-xs text-cyan-100/90 leading-relaxed">
                        {win.isProcessing ? <span className="opacity-50 italic">Executing AI command...</span> : win.copilotDiagnosis}
                      </p>

                      {/* Quick Fix & Inspection Chips */}
                      {!win.isProcessing && (win.quickFixes.length > 0 || win.dirtRegex) && (
                        <div className="flex flex-wrap gap-2 mt-2">
                          {win.quickFixes.map((fix, idx) => (
                            <button key={idx} onClick={() => executeCopilotCommand(win.id, win.filename, fix)} className="px-3 py-1.5 bg-slate-900 hover:bg-cyan-950/50 border border-slate-700 hover:border-cyan-700 text-cyan-300 text-[10px] rounded-full transition-all flex items-center gap-1 shadow-sm">
                              <Check className="w-3 h-3" /> {fix}
                            </button>
                          ))}

                          {/* NEW: AI Auto-Lens Isolation Button */}
                          {win.dirtRegex && (
                            <button
                              onClick={() => {
                                updateWindow(win.id, { searchQuery: win.dirtRegex });
                                refreshWindowData(win.id, win.filename, 1, win.dirtRegex, false);
                              }}
                              className="px-3 py-1.5 bg-amber-950/30 hover:bg-amber-900/50 border border-amber-800/50 hover:border-amber-600 text-amber-400 text-[10px] rounded-full transition-all flex items-center gap-1 shadow-sm ml-auto"
                            >
                              <Search className="w-3 h-3" /> Inspect Anomaly
                            </button>
                          )}
                        </div>
                      )}
                    </div>
                  </div>

                  {/* Custom Copilot Input */}
                  <div className="relative mt-1">
                    {/* NEW: Protected Action Override Confirmation Banner */}
                    {win.pendingOverride && (
                      <div className="mb-3 p-3 rounded-lg bg-amber-950/30 border border-amber-700/60 flex flex-col gap-2 animate-in fade-in slide-in-from-top-1">
                        <div className="flex items-start justify-between gap-2">
                          <div className="flex items-center gap-2 text-amber-400 text-xs font-bold">
                            <ShieldAlert className="w-4 h-4 shrink-0" />
                            <span>Protected Action Requires Confirmation</span>
                          </div>
                          <span className="text-[10px] font-mono text-amber-300/80">Human Override Gate</span>
                        </div>
                        <p className="text-[11px] text-slate-300 leading-relaxed">{win.pendingOverride.warning}</p>

                        {/* Explicitly show the user what AI tool and target column will be executed */}
                        {win.pendingOverride.plannedActions && win.pendingOverride.plannedActions.length > 0 && (
                          <div className="flex flex-wrap gap-1.5 my-1">
                            {win.pendingOverride.plannedActions.map((act, aIdx) => (
                              <span key={aIdx} className="px-2 py-1 rounded bg-slate-900 border border-amber-800/50 text-[10px] font-mono text-cyan-300">
                                Action: <strong className="text-amber-300">{act.action}</strong> | Target Column: <strong className="text-white">{act.col || 'Dataset'}</strong>
                              </span>
                            ))}
                          </div>
                        )}

                        <div className="flex justify-end gap-2 mt-1">
                          <button
                            onClick={() => updateWindow(win.id, { pendingOverride: null, copilotFeedback: 'Action cancelled by user.' })}
                            className="px-3 py-1 rounded bg-slate-900 hover:bg-slate-800 border border-slate-700 text-slate-400 hover:text-white text-[10px] font-bold uppercase tracking-wider transition-colors"
                          >
                            Cancel
                          </button>
                          <button
                            onClick={() => executeCopilotCommand(win.id, win.filename, win.pendingOverride.directive, true, win.pendingOverride.plannedActions)}
                            className="px-3 py-1 rounded bg-amber-600 hover:bg-amber-500 text-white text-[10px] font-bold uppercase tracking-wider transition-colors shadow-sm"
                          >
                            Force Execute
                          </button>
                        </div>
                      </div>
                    )}

                    {/* NEW: Local Editor Feedback Intimation */}
                    {win.copilotFeedback && (
                      <div className={`text-[11px] mb-2 px-1 font-medium animate-in fade-in slide-in-from-bottom-1 ${win.copilotFeedback.startsWith('✅') ? 'text-emerald-400' : 'text-red-400'}`}>
                        {win.copilotFeedback}
                      </div>
                    )}

                    <input
                      type="text"
                      placeholder="Type custom instructions here (e.g. 'Extract the last 4 digits of the ID column')..."
                      value={win.copilotInput}
                      // Clear the feedback message the moment the user starts typing something new
                      onChange={(e) => updateWindow(win.id, { copilotInput: e.target.value, copilotFeedback: null })}
                      onKeyDown={(e) => e.key === 'Enter' && executeCopilotCommand(win.id, win.filename, win.copilotInput)}
                      disabled={win.isProcessing}
                      className="w-full bg-slate-900/50 border border-slate-700 rounded-lg pl-3 pr-10 py-2.5 text-xs text-slate-200 focus:outline-none focus:border-cyan-500 focus:ring-1 focus:ring-cyan-500 transition-all disabled:opacity-50"
                    />
                    <button
                      onClick={() => executeCopilotCommand(win.id, win.filename, win.copilotInput)}
                      disabled={win.isProcessing || !win.copilotInput.trim()}
                      className="absolute right-2 bottom-2 p-1 text-slate-400 hover:text-cyan-400 disabled:opacity-30 transition-colors"
                    >
                      <Send className="w-4 h-4" />
                    </button>
                  </div>
                </div>

                {/* 3. GRID TOOLBAR (HEATMAP & ISOLATION FILTER) */}
                <div className="px-3 py-2 bg-slate-900 border-b border-slate-800 flex justify-between items-center shrink-0">

                  <div className="flex items-center gap-4">
                    <button
                      onClick={() => updateWindow(win.id, { showHeatmap: !win.showHeatmap })}
                      className={`flex items-center gap-1.5 px-3 py-1.5 rounded-md text-[10px] font-bold uppercase tracking-wider transition-colors border ${win.showHeatmap ? 'bg-cyan-950/30 border-cyan-800/50 text-cyan-400' : 'bg-slate-950 border-slate-800 text-slate-500 hover:text-slate-300'}`}
                    >
                      <Eye className="w-3.5 h-3.5" /> Forensic Heatmap {win.showHeatmap ? 'ON' : 'OFF'}
                    </button>

                    {/* NEW: INLINE HEATMAP LEGEND */}
                    {win.showHeatmap && (
                      <div className="flex items-center gap-3 text-[9px] uppercase tracking-widest font-bold">
                        <span className="flex items-center gap-1 text-red-400"><span className="w-2 h-2 rounded-sm bg-red-950/80 border border-red-800"></span> Null / Empty</span>
                        <span className="flex items-center gap-1 text-purple-400"><span className="w-2 h-2 rounded-sm bg-purple-950/80 border border-purple-800"></span> Arrays / Corrupt</span>
                        <span className="flex items-center gap-1 text-amber-400"><span className="w-2 h-2 rounded-sm bg-amber-950/80 border border-amber-800"></span> Math Outlier</span>
                      </div>
                    )}
                  </div>

                  <div className="flex items-center bg-slate-950 border border-slate-800 rounded-lg px-3 py-1.5 focus-within:border-cyan-800 transition-colors w-64 relative">
                    <Filter className="w-3.5 h-3.5 text-slate-500 mr-2 shrink-0" />
                    <input
                      type="text"
                      placeholder="Isolate rows (e.g. 'Show Nulls')..."
                      value={win.searchQuery}
                      onChange={(e) => updateWindow(win.id, { searchQuery: e.target.value })}
                      onKeyDown={(e) => e.key === 'Enter' && refreshWindowData(win.id, win.filename, 1, win.searchQuery, false)}
                      className="bg-transparent border-none text-xs text-slate-200 focus:outline-none w-full pr-6"
                    />
                    {/* NEW: Clear Filter Button */}
                    {win.searchQuery && (
                      <button
                        onClick={() => {
                          updateWindow(win.id, { searchQuery: '' });
                          refreshWindowData(win.id, win.filename, 1, '', false);
                        }}
                        className="absolute right-2 text-slate-500 hover:text-red-400 transition-colors"
                      >
                        <XCircle className="w-3.5 h-3.5" />
                      </button>
                    )}
                  </div>
                </div>

                {/* 4. THE FORENSIC GRID (WITH CHECKBOXES & HEALTH BARS) */}
                <div className="flex-1 overflow-auto bg-slate-950 relative">
                  {win.isProcessing && (
                     <div className="absolute inset-0 z-20 bg-slate-950/50 backdrop-blur-[1px] flex items-center justify-center">
                       <RefreshCw className="w-6 h-6 text-cyan-500 animate-spin opacity-80" />
                     </div>
                  )}

                  <table className="w-full text-xs text-left whitespace-nowrap">
                    <thead className="bg-slate-900 text-slate-400 sticky top-0 z-10 shadow-sm border-b border-slate-800">
                      <tr>
                        {/* Master Checkbox */}
                        <th className="px-4 py-2.5 w-10">
                          <input
                            type="checkbox"
                            className="accent-cyan-600 bg-slate-900 border-slate-700 rounded cursor-pointer"
                            checked={win.selectedRows?.length === win.data.length && win.data.length > 0}
                            onChange={(e) => {
                              const allIds = e.target.checked ? win.data.map(r => r._row_id) : [];
                              updateWindow(win.id, { selectedRows: allIds });
                            }}
                          />
                        </th>
                        {win.columns.map(col => {
                          // Dynamic Header Quality Bar
                          const nullCount = win.data.filter(r => r._dirt_flags && r._dirt_flags[col] === 'null').length;
                          const healthPct = win.data.length > 0 ? ((win.data.length - nullCount) / win.data.length) * 100 : 100;

                          return (
                            <th
                              key={col}
                              className="px-4 py-2.5 font-mono font-medium cursor-context-menu relative group"
                              onContextMenu={(e) => {
                                e.preventDefault();
                                setContextMenu({ visible: true, x: e.clientX, y: e.clientY, col: col, windowId: win.id });
                              }}
                            >
                              {col}
                              {/* 4-pixel Header Quality Bar */}
                              <div className="absolute bottom-0 left-0 h-1 bg-red-900/50 w-full">
                                <div className="h-full bg-emerald-500/80" style={{ width: `${healthPct}%` }}></div>
                              </div>
                            </th>
                          )
                        })}
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-800/50 text-slate-300">
                      {win.data.map((row, i) => (
                        <tr key={i} className={`transition-colors ${win.selectedRows?.includes(row._row_id) ? 'bg-cyan-950/20' : 'hover:bg-slate-900/50'}`}>
                          {/* Row Checkbox */}
                          <td className="px-4 py-1.5 border-r border-slate-800/30">
                             <input
                               type="checkbox"
                               className="accent-cyan-600 bg-slate-900 border-slate-700 rounded cursor-pointer"
                               checked={win.selectedRows?.includes(row._row_id) || false}
                               onChange={(e) => {
                                 const current = win.selectedRows || [];
                                 const updated = e.target.checked
                                   ? [...current, row._row_id]
                                   : current.filter(id => id !== row._row_id);
                                 updateWindow(win.id, { selectedRows: updated });
                               }}
                             />
                          </td>
                          {win.columns.map(col => {
                            const cellValue = String(row[col] || '');
                            const isEditingCell = win.editingCell.rowIndex === i && win.editingCell.col === col;

                            // Determine Heatmap Color
                            let heatClass = "";
                            if (win.showHeatmap && row._dirt_flags && row._dirt_flags[col]) {
                               const flag = row._dirt_flags[col];
                               if (flag === 'null') heatClass = "bg-red-950/40 text-red-400/90";
                               else if (flag === 'visual') heatClass = "bg-purple-950/40 text-purple-300";
                               else if (flag === 'outlier') heatClass = "bg-amber-950/30 text-amber-400/90";
                            }

                            // Visual cue for empty/null if heatmap is on
                            const isBlank = win.showHeatmap && row._dirt_flags && row._dirt_flags[col] === 'null';

                            return (
                              <td
                                key={col}
                                onDoubleClick={() => updateWindow(win.id, { editingCell: { rowIndex: i, col: col, value: cellValue } })}
                                className={`px-4 py-1.5 border-r border-slate-800/30 cursor-text h-8 relative ${heatClass} ${isEditingCell ? 'bg-slate-900' : ''}`}
                              >
                                {isEditingCell ? (
                                  <div className="absolute left-0 top-0 h-full min-w-[240px] p-1 flex items-center gap-1 border-2 border-cyan-500 bg-slate-950 shadow-[0_0_30px_rgba(0,0,0,0.9)] z-[999] rounded">
                                    <input
                                      autoFocus
                                      type="text"
                                      value={win.editingCell.value}
                                      onChange={(e) => updateWindow(win.id, { editingCell: { ...win.editingCell, value: e.target.value } })}
                                      onKeyDown={(e) => {
                                        if (e.key === 'Enter') saveCellEdit(win.id, win.filename, i, col, win.editingCell.value, row._row_id);
                                        if (e.key === 'Escape') updateWindow(win.id, { editingCell: { rowIndex: null, col: null, value: '' } });
                                      }}
                                      className="flex-1 bg-transparent text-cyan-300 px-2 outline-none text-[11px] font-mono w-full"
                                      placeholder="Force value..."
                                    />
                                    {/* TIER 1: FORCE FILL */}
                                    <button onClick={() => saveCellEdit(win.id, win.filename, i, col, win.editingCell.value, row._row_id)} className="shrink-0 px-2 py-1 text-[9px] font-bold bg-cyan-700 hover:bg-cyan-600 text-white rounded transition-colors">SAVE</button>

                                    {/* TIER 2: AI INFER */}
                                    <button onClick={() => {
                                        executeCopilotCommand(win.id, win.filename, `Infer the missing or correct value for column '${col}' where internal _row_id is ${row._row_id}. Use surrounding row data as context.`);
                                        updateWindow(win.id, { editingCell: { rowIndex: null, col: null, value: '' } });
                                    }} className="shrink-0 px-2 py-1 text-[9px] font-bold bg-purple-700 hover:bg-purple-600 text-white rounded flex items-center gap-1 transition-colors"><Sparkles className="w-2.5 h-2.5"/> INFER</button>

                                    {/* TIER 3: KEEP NULL (PROVENANCE) */}
                                    <button onClick={() => saveCellEdit(win.id, win.filename, i, col, "", row._row_id)} className="shrink-0 px-2 py-1 text-[9px] font-bold bg-slate-700 hover:bg-slate-600 text-white rounded transition-colors" title="Lock as empty to preserve integrity">NULL</button>
                                  </div>
                                ) : (
                                  isBlank ? <span className="italic opacity-30 text-[10px]">null</span> : cellValue
                                )}
                              </td>
                            );
                          })}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>

                {/* 5. PAGINATION FOOTER */}
                <div className="p-2.5 border-t border-slate-800 bg-slate-900 flex justify-between items-center shrink-0">
                  <div className="flex items-center gap-2">
                    <button onClick={() => refreshWindowData(win.id, win.filename, Math.max(1, win.page - 1), win.searchQuery, win.isolateDirt)} disabled={win.page === 1 || win.isProcessing} className="p-1 rounded-md text-slate-500 hover:text-white hover:bg-slate-800 disabled:opacity-30 transition-colors"><ChevronLeft className="w-4 h-4" /></button>
                    <span className="text-[10px] font-mono text-slate-500">Pg {win.page} / {win.totalPages}</span>
                    <button onClick={() => refreshWindowData(win.id, win.filename, Math.min(win.totalPages, win.page + 1), win.searchQuery, win.isolateDirt)} disabled={win.page === win.totalPages || win.isProcessing} className="p-1 rounded-md text-slate-500 hover:text-white hover:bg-slate-800 disabled:opacity-30 transition-colors"><ChevronRight className="w-4 h-4" /></button>
                  </div>
                  <span className="text-[9px] text-slate-600 uppercase tracking-widest font-bold">Double-click any cell to edit</span>
                </div>

                {/* Floating Bulk Row Actions */}
                {win.selectedRows && win.selectedRows.length > 0 && (
                  <div className="absolute bottom-14 left-1/2 -translate-x-1/2 bg-slate-800 border border-slate-700 shadow-2xl rounded-full px-4 py-2 flex items-center gap-4 z-50 animate-in slide-in-from-bottom-2">
                    <span className="text-xs font-bold text-cyan-400">{win.selectedRows.length} rows selected</span>
                    <div className="w-px h-4 bg-slate-700"></div>
                    <button
                      onClick={() => {
                        const prompt = `Drop rows where internal _row_id is in [${win.selectedRows.join(',')}]`;
                        executeCopilotCommand(win.id, win.filename, prompt);
                        updateWindow(win.id, { selectedRows: [] });
                      }}
                      className="text-[10px] uppercase font-bold tracking-wider text-red-400 hover:text-red-300 transition-colors"
                    >
                      Delete Selected
                    </button>
                  </div>
                )}

              </div>
            );
          })}
        </div>
      )}

      {/* Global Right-Click Context Menu */}
      {contextMenu.visible && (
        <div
          className="fixed z-[999] bg-slate-900 border border-slate-700 rounded-lg shadow-2xl flex flex-col w-48 overflow-hidden animate-in fade-in zoom-in duration-100"
          style={{ top: contextMenu.y, left: contextMenu.x }}
        >
          <div className="px-3 py-2 bg-slate-950 border-b border-slate-800 text-[10px] uppercase font-bold tracking-widest text-slate-500">
            Column: <span className="text-cyan-400">{contextMenu.col}</span>
          </div>
          <button
            onClick={() => {
              const win = openWindows.find(w => w.id === contextMenu.windowId);
              executeCopilotCommand(win.id, win.filename, `Rename column '${contextMenu.col}' to something else`);
            }}
            className="px-4 py-2.5 text-xs text-left text-slate-300 hover:bg-slate-800 hover:text-cyan-400 transition-colors"
          >
            Rename Column
          </button>
          <button
            onClick={() => {
              const win = openWindows.find(w => w.id === contextMenu.windowId);
              executeCopilotCommand(win.id, win.filename, `Convert column '${contextMenu.col}' to numeric type`);
            }}
            className="px-4 py-2.5 text-xs text-left text-slate-300 hover:bg-slate-800 hover:text-cyan-400 transition-colors border-t border-slate-800/50"
          >
            Cast to Numeric
          </button>
          <button
            onClick={() => {
              const win = openWindows.find(w => w.id === contextMenu.windowId);
              executeCopilotCommand(win.id, win.filename, `Drop the column '${contextMenu.col}' entirely`);
            }}
            className="px-4 py-2.5 text-xs text-left text-red-400 hover:bg-red-950/50 transition-colors border-t border-slate-800/50"
          >
            Drop Column
          </button>
        </div>
      )}

      {/* --- LEFT PANEL: DATA POOL --- */}
      <div
        style={{ width: isSidebarOpen && !isCanvasMaximized && !isChatMaximized ? `${sidebarWidth}px` : '0px' }}
        className={`shrink-0 border-r border-slate-800 bg-slate-950 flex flex-col justify-between relative z-10 transition-[width] duration-300 ease-in-out ${(!isSidebarOpen || isCanvasMaximized || isChatMaximized) ? 'overflow-hidden border-none' : ''}`}
      >
        {/* Draggable Resizer for Sidebar */}
        {isSidebarOpen && !isCanvasMaximized && !isChatMaximized && (
          <div onMouseDown={startResizingSidebar} className="w-3 cursor-col-resize hover:bg-cyan-500/50 bg-transparent absolute right-0 top-0 bottom-0 z-50 transition-colors -mr-1.5" />
        )}

        {/* We wrap the inner content in a fixed min-width container so it doesn't crush while hiding */}
        <div className="p-5 overflow-y-auto w-full min-w-[250px] h-full">
        <div>
          <div className="mb-6 flex justify-between items-start">
            <div>
              <h2 className="text-lg font-bold tracking-tight text-slate-100 flex items-center gap-2"><Database className="w-4 h-4 text-cyan-400" /> Data Assets</h2>
              <div className="flex items-center gap-2 mt-1">
                <p className="text-[10px] text-slate-500 uppercase tracking-widest">Active Workspace</p>
                {files.some(f => f.status === 'Sanitized' || f.status === 'Unresolved') && (
                  <button
                    onClick={() => {
                      const eligible = files.filter(f => f.status === 'Sanitized' || f.status === 'Unresolved').map(f => f.name);
                      if (selectedChatFiles.length === eligible.length) setSelectedChatFiles([]);
                      else setSelectedChatFiles(eligible);
                    }}
                    className="text-[9px] font-mono uppercase px-1.5 py-0.5 rounded bg-cyan-950/60 hover:bg-cyan-900 border border-cyan-800/60 text-cyan-300 transition-colors"
                  >
                    {selectedChatFiles.length === files.filter(f => f.status === 'Sanitized' || f.status === 'Unresolved').length ? 'Unselect All' : '☑️ Select All'}
                  </button>
                )}
              </div>
            </div>
            <button
              onClick={() => setIsSidebarOpen(false)}
              className="p-1.5 bg-slate-900 hover:bg-slate-800 border border-slate-700 hover:border-cyan-700 rounded-md text-slate-400 hover:text-cyan-400 transition-all shadow-sm"
              title="Hide Data Assets"
            >
              <ChevronLeft className="w-4 h-4" />
            </button>
          </div>

          <div onDragOver={handleDragOver} onDrop={handleDrop} onClick={() => fileInputRef.current.click()} className={`border border-dashed rounded-xl p-5 text-center transition-all cursor-pointer mb-3 group ${isUploading ? 'border-cyan-500 bg-cyan-950/10' : 'border-slate-700 hover:border-cyan-500 hover:bg-slate-900/50'}`}>
            <Upload className={`w-5 h-5 mx-auto mb-2 text-slate-500 group-hover:text-cyan-400 transition-colors ${isUploading && 'animate-pulse'}`} />
            <p className="text-slate-400 text-xs">Drop files or click</p>
          </div>
          <input type="file" ref={fileInputRef} onChange={(e) => processFiles(Array.from(e.target.files))} className="hidden" multiple />

          <div className="mb-6 flex gap-2">
            <button onClick={() => bypassInputRef.current.click()} className="flex-1 py-2 text-[10px] bg-slate-900 border border-slate-800 rounded-lg text-slate-400 hover:text-emerald-400 hover:border-emerald-900/50 transition-colors font-medium">Bypass Import</button>
            <input type="file" ref={bypassInputRef} onChange={handleBypassUpload} className="hidden" />
            <button onClick={() => setShowDbModal(true)} className="flex-1 py-2 text-[10px] bg-slate-900 border border-slate-800 rounded-lg text-slate-400 hover:text-cyan-400 hover:border-cyan-900/50 transition-colors font-medium">Connect DB</button>
            <button onClick={clearVectorCache} className="flex-1 py-2 text-[10px] bg-slate-900 border border-slate-800 rounded-lg text-slate-400 hover:text-red-400 hover:border-red-900/50 transition-colors font-medium">Wipe Cache</button>
          </div>

          {files.length > 0 && files.some(f => f.status.includes('Raw')) && (
            <div className="mb-4 pt-4 border-t border-slate-800">
              <input type="text" value={domainContext} onChange={(e) => setDomainContext(e.target.value)} placeholder="Domain context (optional)..." className="w-full bg-slate-900 border border-slate-800 rounded-lg px-3 py-2.5 text-xs text-slate-300 focus:outline-none focus:border-cyan-700 mb-2 transition-colors" />
              <button onClick={triggerSwarm} disabled={isCleaning} className="w-full bg-slate-100 hover:bg-white text-slate-900 px-4 py-2.5 rounded-lg text-xs font-bold transition-all shadow-[0_0_15px_rgba(255,255,255,0.1)] flex items-center justify-center gap-2">
                {isCleaning ? <RefreshCw className="w-3.5 h-3.5 animate-spin" /> : <ChartIcon className="w-3.5 h-3.5 hidden" />}
                {isCleaning ? 'Isolating Anomalies...' : 'Execute Swarm Cleaning'}
              </button>
            </div>
          )}

          {files.some(f => f.status.includes('Failed') || f.status === 'Unresolved') && (
            <button
              onClick={async () => {
                addToast('Retrying failed files...', 'info');
                try {
                  const res = await fetch('http://127.0.0.1:5000/api/retry', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({}) });
                  const data = await res.json();

                  if (res.ok) {
                    addToast('Retry pipeline completed successfully!', 'success');
                    const fRes = await fetch('http://127.0.0.1:5000/api/workspace-files');
                    if (fRes.ok) {
                      const fData = await fRes.json();
                      if (fData.files) setFiles(fData.files);
                    }
                  } else {
                    addToast(`Retry Error: ${data.error || 'Check API limits.'}`, 'error');
                  }
                } catch(error) {
                    addToast('Network error during retry.', 'error');
                }
              }}
              className="w-full bg-amber-600 hover:bg-amber-500 text-white px-4 py-2 rounded-lg text-xs font-bold transition-all mt-2 shadow-md flex items-center justify-center gap-2"
            >
              <RefreshCw className="w-3.5 h-3.5" /> Retry Failed Files
            </button>
          )}

          {liveThoughts.length > 0 && (
            <div className="mb-6 border border-cyan-900/50 rounded-lg bg-slate-950/80 overflow-hidden shadow-[0_0_15px_rgba(8,145,178,0.15)] transition-all flex flex-col">

              {/* 1. HEADER ROW WITH ALL CONTROLS INLINE */}
              <div className="w-full px-3 py-2 flex items-center justify-between bg-slate-900/80 border-b border-slate-800/50">
                <div
                  className="flex items-center gap-2 cursor-pointer flex-1 overflow-hidden"
                  onClick={() => setIsThinkingOpen(!isThinkingOpen)}
                >
                  <div className="w-2 h-2 rounded-full bg-cyan-400 animate-pulse shrink-0"></div>
                  <span className="text-[10px] font-bold text-cyan-400 uppercase tracking-widest truncate pr-2" title={liveThoughts.length > 0 ? `[${liveThoughts[liveThoughts.length - 1].agent}] Active` : "Swarm Active"}>
                    {liveThoughts.length > 0 ? `[${liveThoughts[liveThoughts.length - 1].agent}] Active` : "Swarm Active"}
                  </span>
                </div>

                <div className="flex items-center gap-1.5 shrink-0">
                  {isThinkingOpen && (
                    <>
                      <button onClick={(e) => { e.stopPropagation(); setIsThoughtsExpanded(!isThoughtsExpanded); }} className="p-1 hover:bg-slate-800 rounded text-slate-400 hover:text-cyan-400 transition-colors" title="Expand Trace">
                         {isThoughtsExpanded ? <Minimize2 className="w-3.5 h-3.5" /> : <Maximize2 className="w-3.5 h-3.5" />}
                      </button>
                      <a href="http://127.0.0.1:5000/api/download-thoughts" download onClick={(e) => e.stopPropagation()} className="p-1 hover:bg-slate-800 rounded text-slate-400 hover:text-emerald-400 transition-colors" title="Download Full Trace">
                         <Download className="w-3.5 h-3.5" />
                      </a>
                      <div className="w-px h-3 bg-slate-700 mx-1"></div>
                    </>
                  )}
                  <button onClick={() => setIsThinkingOpen(!isThinkingOpen)} className="p-1 hover:bg-slate-800 rounded transition-colors">
                    {isThinkingOpen ? <ChevronLeft className="w-3.5 h-3.5 text-cyan-500 -rotate-90" /> : <ChevronLeft className="w-3.5 h-3.5 text-cyan-500 rotate-180" />}
                  </button>
                </div>
              </div>

              {/* 2. TERMINAL CONTENT (Free from floating absolute buttons) */}
              {isThinkingOpen && (
                <div className={`p-3 overflow-y-auto space-y-2 font-mono text-[10px] transition-all scrollbar-thin ${isThoughtsExpanded ? 'max-h-[60vh]' : 'max-h-48'}`}>

                  {(isThoughtsExpanded ? liveThoughts : liveThoughts.slice(-5)).map((log, i) => (
                    <div key={i} className="flex flex-col opacity-90 animate-in fade-in slide-in-from-bottom-2 duration-300">
                      <span className="text-slate-500">[{log.time}] <strong className={`${log.agent === 'Healer Agent' ? 'text-amber-400' : log.agent === 'Critic Agent' ? 'text-emerald-400' : 'text-cyan-500'}`}>{log.agent}</strong>:</span>
                      <span className="text-slate-300 ml-2 leading-relaxed">{log.thought}</span>
                    </div>
                  ))}

                  {!isThoughtsExpanded && (
                    <div className="flex gap-2 items-center ml-2 pt-1 pb-1">
                      <span className="w-1.5 h-1.5 bg-slate-500 rounded-full animate-bounce"></span>
                      <span className="w-1.5 h-1.5 bg-slate-500 rounded-full animate-bounce delay-75"></span>
                      <span className="w-1.5 h-1.5 bg-slate-500 rounded-full animate-bounce delay-150"></span>
                    </div>
                  )}
                </div>
              )}
            </div>
          )}

          <div className="space-y-2">
            {files.map((file, idx) => (
              <div key={idx} className={`group relative rounded-xl p-3 ${(file.status === 'Sanitized' || file.status === 'Unresolved') ? 'pl-9' : ''} border transition-all duration-300 ${file.status === 'Quarantined' ? 'bg-orange-950/20 border-orange-900/50 hover:bg-orange-900/40' : 'bg-slate-900/40 hover:bg-slate-900 border-slate-800/80 hover:border-slate-700'}`}>

                {(file.status === 'Sanitized' || file.status === 'Unresolved') && (
                  <div className="absolute left-3 top-3.5 z-10">
                    <input
                      type="checkbox"
                      className="appearance-none w-4 h-4 bg-slate-950 border border-slate-500 hover:border-cyan-400 rounded flex-shrink-0 cursor-pointer checked:bg-cyan-500 checked:border-cyan-500 relative transition-all before:content-[''] checked:before:absolute checked:before:left-[4px] checked:before:top-[1px] checked:before:w-1.5 checked:before:h-2.5 checked:before:border-r-2 checked:before:border-b-2 checked:before:border-slate-950 checked:before:rotate-45 shadow-inner"
                      title="Select for Executive Analytics"
                      checked={selectedChatFiles.includes(file.name)}
                      onChange={(e) => {
                        e.stopPropagation();
                        if(e.target.checked) setSelectedChatFiles(prev => [...prev, file.name]);
                        else setSelectedChatFiles(prev => prev.filter(f => f !== file.name));
                      }}
                    />
                  </div>
                )}

                {/* Clickable Header for Data Dictionary */}
                <div
                  className="flex justify-between items-start mb-2 cursor-pointer hover:text-cyan-400 transition-colors"
                  onClick={() => file.status !== 'Raw' && file.status !== 'Failed' && toggleFileExpansion(file.name)}
                >
                  <p className="text-xs font-medium truncate pr-2 text-slate-300 group-hover:text-cyan-400" title="Click to view Data Dictionary">{file.name}</p>
                  <div className="flex items-center gap-1.5 shrink-0">
                    <span className={`w-1.5 h-1.5 rounded-full ${file.status === 'Sanitized' ? 'bg-emerald-400 shadow-[0_0_5px_#34d399]' : file.status === 'Raw' ? 'bg-slate-500' : file.status === 'Requires Review' ? 'bg-yellow-400 shadow-[0_0_5px_#facc15] animate-pulse' : file.status === 'Unresolved' ? 'bg-amber-500 shadow-[0_0_5px_#f59e0b]' : file.status === 'Quarantined' ? 'bg-orange-500 shadow-[0_0_5px_#ea580c]' : 'bg-red-500'}`}></span>
                    <span className={`text-[9px] uppercase tracking-wider font-semibold ${file.status === 'Quarantined' ? 'text-orange-400' : 'text-slate-500'}`}>
                      {file.status === 'Raw' ? 'Staged' : file.status}
                    </span>
                  </div>
                </div>

                {/* EXPANDABLE DATA DICTIONARY VIEW */}
                {expandedFile === file.name && (
                  <div className="mt-2 mb-3 p-2.5 bg-slate-950/80 rounded-lg border border-slate-800/80 shadow-inner animate-in slide-in-from-top-2 fade-in duration-200">
                     <p className="text-[9px] uppercase tracking-widest text-slate-500 mb-2 flex items-center gap-1"><Database className="w-3 h-3 text-cyan-500"/> Data Dictionary</p>
                     <div className="flex flex-wrap gap-1.5 max-h-32 overflow-y-auto scrollbar-thin">
                       {fileSchema.map((col, cIdx) => (
                         <span key={cIdx} className="text-[9px] px-1.5 py-0.5 bg-slate-800 border border-slate-700 text-cyan-300 rounded overflow-hidden text-ellipsis max-w-full font-mono shadow-sm cursor-default">
                           {col}
                         </span>
                       ))}
                     </div>
                  </div>
                )}

                <div className="flex gap-3 mt-1 border-t border-slate-800/50 pt-2 opacity-60 group-hover:opacity-100 transition-opacity">
                  {file.status === 'Requires Review' ? (
                    <button onClick={() => openHitlReview(file.name)} className="text-yellow-400 hover:text-yellow-300 flex items-center gap-1 text-[10px] font-medium transition-colors"><AlertCircle className="w-3 h-3" /> Safety Gate</button>
                  ) : (
                    <button onClick={(e) => { e.stopPropagation(); openGridWindow(file.name); }} className={`${file.status === 'Quarantined' ? 'text-orange-400 hover:text-orange-300' : 'text-slate-400 hover:text-cyan-400'} flex items-center gap-1 text-[10px] font-medium transition-colors`}><Eye className="w-3 h-3" /> Grid View</button>
                  )}

                  {(file.status === 'Sanitized' || file.status === 'Unresolved') && (
                    <button onClick={(e) => { e.stopPropagation(); fetchAndShowAudit(file.name); }} className="text-slate-400 hover:text-emerald-400 flex items-center gap-1 text-[10px] font-medium transition-colors"><ShieldAlert className="w-3 h-3" /> Forensics</button>
                  )}

                  {(file.status === 'Sanitized' || file.status === 'Unresolved' || file.status === 'Quarantined') && (
                    <>
                      {/* THE NEW RE-STAGE BUTTON */}
                      <button
                        onClick={(e) => { e.stopPropagation(); revertFileToRaw(file.name); }}
                        className="text-slate-400 hover:text-orange-400 flex items-center gap-1 text-[10px] font-medium transition-colors"
                        title="Revert to Raw and Re-run Swarm"
                      >
                        <RefreshCw className="w-3 h-3" /> Re-Stage
                      </button>

                      <a
                        href={`http://127.0.0.1:5000/api/download/${file.status === 'Quarantined' ? file.name : 'full_cleaned_' + file.name.split('.')[0] + (file.name.endsWith('.xlsx') || file.name.endsWith('.xls') || file.name.endsWith('.parquet') || file.name.endsWith('.sqlite') || file.name.endsWith('.db') ? '.' + file.name.split('.').pop() : '.csv')}`}
                        download
                        onClick={(e) => e.stopPropagation()}
                        className="text-slate-400 hover:text-cyan-400 flex items-center gap-1 text-[10px] font-medium transition-colors ml-auto"
                      >
                        <Download className="w-3 h-3" /> DL
                      </a>
                    </>
                  )}
                </div>
              </div>
            ))}
          </div>
        </div>
        </div>
      </div>

      {/* --- CENTER PANEL: CHART CANVAS --- */}
      <div className={`${isChatMaximized ? 'hidden' : 'flex-1'} flex flex-col p-8 bg-slate-950 relative z-0 transition-all duration-300 min-w-0`}>
        {/* Floating Maximize Button */}
        <button onClick={() => setIsCanvasMaximized(!isCanvasMaximized)} className="absolute top-4 right-4 p-2 bg-slate-900 hover:bg-slate-800 border border-slate-800 rounded-md text-slate-400 hover:text-cyan-400 transition-colors z-50 shadow-md">
          {isCanvasMaximized ? <Minimize2 className="w-4 h-4" /> : <Maximize2 className="w-4 h-4" />}
        </button>

        <div className="flex-1 bg-slate-900/30 rounded-2xl border border-slate-800/50 flex items-center justify-center p-6 relative overflow-hidden">
           <div className="absolute top-1/2 left-1/2 -translate-x-1/2 -translate-y-1/2 w-96 h-96 bg-cyan-900/10 blur-[100px] rounded-full pointer-events-none"></div>

           {activeChart ? (
             <div className="w-full h-full flex flex-col relative z-10">
               <div className="flex justify-between items-center mb-6">
                 <h4 className="text-sm font-semibold tracking-wide text-slate-300 font-mono">Statistical Rendering</h4>
                 <button onClick={() => setActiveChart(null)} className="text-[10px] bg-slate-900 hover:bg-slate-800 border border-slate-700 rounded-md px-3 py-1 text-slate-400 transition-colors">Dismiss</button>
               </div>
               <div className="flex-1 min-h-0 w-full h-full pb-4" >
                 {renderChart()}</div>
             </div>
           ) : (
             <div className="text-center relative z-10">
               <ChartIcon className="w-8 h-8 text-slate-700 mx-auto mb-4" strokeWidth={1} />
               <p className="text-slate-600 font-mono text-xs tracking-widest uppercase">Canvas Idle</p>
             </div>
           )}
        </div>
      </div>

      {/* --- RIGHT PANEL: CHAT WINDOW --- */}
      <div
        style={{ width: !isChatOpen ? '0px' : (isCanvasMaximized ? '0px' : (isChatMaximized ? '100%' : `${chatWidth}px`)) }}
        className={`shrink-0 border-l border-slate-800 bg-slate-950 flex flex-col justify-between relative z-10 transition-[width] duration-300 ease-in-out ${(!isChatOpen || isCanvasMaximized) ? 'overflow-hidden border-none' : ''}`}
      >
        {/* Draggable Resizer for Chat */}
        {!isCanvasMaximized && !isChatMaximized && (
          <div onMouseDown={startResizingChat} className="w-1.5 cursor-col-resize hover:bg-cyan-500/50 bg-transparent absolute left-0 top-0 bottom-0 z-50 transition-colors -ml-[3px]" />
        )}

        {/* Chat Header */}
        <div className="p-5 border-b border-slate-800 flex items-center justify-between shrink-0 bg-slate-900/50 min-w-[300px]">
          <div className="flex items-center gap-3">
            {/* NEW: COLLAPSE CHAT BUTTON */}
            <button onClick={() => setIsChatOpen(false)} className="text-slate-400 hover:text-cyan-400 p-1.5 rounded-md hover:bg-slate-800 transition-colors border border-transparent hover:border-slate-700 shadow-sm" title="Hide AI Analyst">
              <ChevronRight className="w-4 h-4" />
            </button>
            <button onClick={() => setIsChatMaximized(!isChatMaximized)} className="text-slate-400 hover:text-cyan-400 p-1.5 rounded-md hover:bg-slate-800 transition-colors">
              {isChatMaximized ? <Minimize2 className="w-4 h-4" /> : <Maximize2 className="w-4 h-4" />}
            </button>
            <h2 className="text-sm font-bold text-slate-200 tracking-tight flex items-center gap-2"><Database className="w-4 h-4 text-cyan-500" /> Executive Analytics</h2>
          </div>

          {/* CURATED FULL-COLOR EXECUTIVE DOSSIER BUTTON */}
          <button
            onClick={async () => {
              const curated = chatHistory
                .filter(m => m.reportPayload && m.reportPayload.includedInReport)
                .map(m => m.reportPayload);
              if (curated.length === 0) {
                addToast('Check at least one analysis bubble below to include in your report.', 'error');
                return;
              }
              const targetFile = selectedChatFiles[0] || curated[0]?.datasets?.[0] || files.find(f => f.status === 'Sanitized')?.name || 'Executive_Portfolio';
              try {
                const res = await fetch('http://127.0.0.1:5000/api/export-analysis', {
                  method: 'POST',
                  headers: { 'Content-Type': 'application/json' },
                  body: JSON.stringify({ file: targetFile, queries: curated })
                });
                if (res.ok) {
                  const blob = await res.blob();
                  const url = URL.createObjectURL(blob);
                  window.open(url, '_blank');
                  addToast(`Opened Executive Report (${curated.length} section${curated.length > 1 ? 's' : ''})! Click 'Save as PDF' inside.`, 'success');
                } else {
                  addToast('Failed to generate Executive Dossier.', 'error');
                }
              } catch (e) {
                addToast('Error exporting report.', 'error');
              }
            }}
            className="px-3 py-1.5 bg-cyan-950 hover:bg-cyan-900 border border-cyan-800/50 text-cyan-400 text-[10px] font-bold uppercase tracking-widest rounded transition-colors flex items-center gap-1.5"
            title="Export Checked Analyses as Full-Color Executive Report (HTML / PDF)"
          >
            <Download className="w-3.5 h-3.5" /> Dossier ({chatHistory.filter(m => m.reportPayload?.includedInReport).length})
          </button>
        </div>

        <div className="flex-1 overflow-y-auto p-5 flex flex-col gap-6 scrollbar-thin">
          {chatHistory.map((msg, idx) => (
            <div key={idx} className={`flex flex-col ${msg.role === 'user' ? 'items-end' : 'items-start'}`}>
              <div className={`text-[13px] p-4 leading-relaxed shadow-sm overflow-hidden ${
                msg.role === 'user'
                  ? 'bg-slate-800 text-slate-200 rounded-2xl rounded-tr-sm max-w-[85%]'
                  : 'bg-slate-900 border border-slate-800 text-slate-300 rounded-2xl rounded-tl-sm w-full'
              }`}>
                {/* DATASET ATTRIBUTION BADGES, MULTI-CHART PDF SELECTOR & REPORT CURATION BAR */}
                {msg.reportPayload && (
                  <div className="flex flex-col gap-2 mb-3 pb-2.5 border-b border-slate-800/80">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex flex-wrap items-center gap-1.5">
                        {(msg.reportPayload.datasets || []).map((ds, dIdx) => (
                          <span key={dIdx} className="px-2 py-0.5 rounded-full bg-cyan-950/60 border border-cyan-800/60 text-[10px] font-mono text-cyan-300">
                            📁 {ds}
                          </span>
                        ))}
                      </div>
                      <div className="flex items-center gap-3">
                        <label className="flex items-center gap-1.5 text-[10px] font-bold uppercase tracking-wider text-slate-400 hover:text-cyan-300 cursor-pointer">
                          <input
                            type="checkbox"
                            className="accent-cyan-500 rounded cursor-pointer"
                            checked={!!msg.reportPayload.includedInReport}
                            onChange={(e) => {
                              const checked = e.target.checked;
                              setChatHistory(prev => prev.map((m, i) => i === idx ? { ...m, reportPayload: { ...m.reportPayload, includedInReport: checked } } : m));
                            }}
                          />
                          Include in Dossier
                        </label>
                        <button
                          onClick={async () => {
                            const targetFile = msg.reportPayload.datasets?.[0] || 'Single_Analysis';
                            const res = await fetch('http://127.0.0.1:5000/api/export-analysis', {
                              method: 'POST',
                              headers: { 'Content-Type': 'application/json' },
                              body: JSON.stringify({ file: targetFile, queries: [msg.reportPayload] })
                            });
                            if (res.ok) {
                              const blob = await res.blob();
                              window.open(URL.createObjectURL(blob), '_blank');
                            }
                          }}
                          className="px-2 py-0.5 rounded bg-slate-800 hover:bg-cyan-950 border border-slate-700 text-[10px] font-bold text-cyan-400 flex items-center gap-1 transition-colors"
                          title="Export ONLY this question as a standalone Executive PDF Report"
                        >
                          <FileText className="w-3 h-3" /> Export PDF
                        </button>
                      </div>
                    </div>

                    {/* MULTI-CHART SELECTOR FOR PDF REPORT */}
                    {msg.reportPayload.chart_data && (
                      <div className="flex flex-wrap items-center gap-1.5 pt-1">
                        <span className="text-[9px] font-mono uppercase tracking-wider text-slate-500 mr-1">PDF Charts:</span>
                        {['bar', 'composed', 'line', 'area', 'pie', 'radar', 'treemap', 'scatter', 'bento'].map(cType => {
                          const currentSelected = msg.reportPayload.chart_data.selected_chart_types || [msg.reportPayload.chart_data.type || 'bar'];
                          const isChecked = currentSelected.includes(cType);
                          return (
                            <button
                              key={cType}
                              onClick={() => {
                                setChatHistory(prev => prev.map((m, i) => {
                                  if (i !== idx || !m.reportPayload?.chart_data) return m;
                                  const cur = m.reportPayload.chart_data.selected_chart_types || [m.reportPayload.chart_data.type || 'bar'];
                                  const nextSel = cur.includes(cType)
                                    ? (cur.length > 1 ? cur.filter(x => x !== cType) : cur)
                                    : [...cur, cType];
                                  return {
                                    ...m,
                                    reportPayload: {
                                      ...m.reportPayload,
                                      chart_data: { ...m.reportPayload.chart_data, selected_chart_types: nextSel }
                                    }
                                  };
                                }));
                              }}
                              className={`px-2 py-0.5 rounded text-[9px] font-mono uppercase transition-all border ${
                                isChecked
                                  ? 'bg-cyan-950/80 border-cyan-500 text-cyan-300 font-bold'
                                  : 'bg-slate-950 border-slate-800 text-slate-500 hover:text-slate-300'
                              }`}
                              title="Toggle this chart view in the downloaded PDF report (select as many as you want!)"
                            >
                              {isChecked ? '☑ ' : ''}{cType}
                            </button>
                          );
                        })}
                      </div>
                    )}
                  </div>
                )}
                {/* --- ENTERPRISE DATA TABLE & MARKDOWN RENDERER WITH CSV EXPORT --- */}
                <div className={`w-full overflow-x-auto space-y-2 ${msg.role === 'user' ? 'text-slate-200' : 'text-slate-300'}`}>
                  <ReactMarkdown
                    remarkPlugins={[remarkGfm]}
                    components={{
                      h3: ({ node, ...props }) => <h3 className="text-sm font-bold text-cyan-400 tracking-wide mt-2 mb-1.5 border-b border-slate-800 pb-1" {...props} />,
                      h4: ({ node, ...props }) => <h4 className="text-xs font-bold text-slate-200 uppercase tracking-wider mt-3 mb-1" {...props} />,
                      p: ({ node, ...props }) => <p className="text-[13px] leading-relaxed mb-2 text-slate-300" {...props} />,
                      ul: ({ node, ...props }) => <ul className="list-disc pl-5 space-y-1 mb-2 text-[12.5px] text-slate-300" {...props} />,
                      ol: ({ node, ...props }) => <ol className="list-decimal pl-5 space-y-1 mb-2 text-[12.5px] text-slate-300" {...props} />,
                      strong: ({ node, ...props }) => <strong className="font-bold text-white" {...props} />,
                      code: ({ node, inline, className, children, ...props }) => {
                        const match = /language-(\w+)/.exec(className || '');
                        if (!inline && match && match[1].toLowerCase() === 'mermaid') {
                          return <MermaidDiagram chart={String(children).replace(/\n$/, '')} />;
                        }
                        return <code className="bg-slate-950 border border-slate-800 px-1.5 py-0.5 rounded text-cyan-300 font-mono text-[11px]" {...props}>{children}</code>;
                      },
                      table: ({ node, children, ...props }) => {
                        let tableRef = null;
                        return (
                          <div className="my-3 rounded-xl border border-slate-700 bg-slate-950/90 shadow-lg overflow-hidden">
                            <div className="px-3 py-1.5 bg-slate-900 border-b border-slate-800 flex items-center justify-between">
                              <span className="text-[10px] font-mono uppercase tracking-widest text-cyan-400 font-bold flex items-center gap-1.5">
                                <Database className="w-3 h-3" /> Structured Data Table
                              </span>
                              <button
                                onClick={() => downloadMarkdownTableAsCsv(tableRef)}
                                className="px-2.5 py-1 rounded bg-slate-800 hover:bg-cyan-950 border border-slate-700 hover:border-cyan-700 text-[10px] font-bold text-cyan-300 flex items-center gap-1 transition-colors"
                                title="Download this table as CSV"
                              >
                                <Download className="w-3 h-3" /> Export CSV
                              </button>
                            </div>
                            <div className="overflow-x-auto max-h-72 scrollbar-thin">
                              <table ref={el => { tableRef = el; }} className="w-full text-left border-collapse whitespace-nowrap text-xs" {...props}>
                                {children}
                              </table>
                            </div>
                          </div>
                        );
                      },
                      thead: ({ node, ...props }) => <thead className="bg-slate-900/95 text-cyan-300 uppercase text-[10px] tracking-wider font-mono sticky top-0 z-10" {...props} />,
                      tbody: ({ node, ...props }) => <tbody className="divide-y divide-slate-800/80 font-mono text-[11px]" {...props} />,
                      tr: ({ node, ...props }) => <tr className="hover:bg-slate-900/60 even:bg-slate-950/40 transition-colors" {...props} />,
                      th: ({ node, ...props }) => <th className="px-3.5 py-2.5 border-b border-r border-slate-700/80 last:border-r-0 font-bold" {...props} />,
                      td: ({ node, ...props }) => <td className="px-3.5 py-2 border-r border-slate-800/60 last:border-r-0 text-slate-300" {...props} />
                    }}
                  >
                    {msg.content}
                  </ReactMarkdown>
                </div>
              </div>
            </div>
          ))}
          <div ref={chatEndRef} />
        </div>

        <div className="p-4 border-t border-slate-800 bg-slate-900/80 shrink-0">

          {/* NEW: AI AUTO-SUGGESTION CHIPS (HIDDEN UNTIL READY) */}
          {selectedChatFiles.length > 0 && (
            <div className="flex flex-wrap gap-2 mb-3">
              <button
                onClick={() => {
                  setChatInput(`Generate a data dictionary briefing for these files. Explain the overall purpose of the dataset, and break down the key columns and what they mean. Do not do any heavy math yet. Just tell me what this file is trying to say.`);
                  setTimeout(() => {
                    document.getElementById('send-chat-btn').click();
                  }, 100);
                }}
                className="text-[10px] bg-cyan-900/40 hover:bg-cyan-800 text-cyan-300 border border-cyan-700/50 px-3 py-1.5 rounded-full transition-all shadow-sm flex items-center gap-1 font-bold"
              >
                <Sparkles className="w-3 h-3" /> Auto-Briefing
              </button>
              <button
                onClick={() => {
                  const eligible = files.filter(f => f.status === 'Sanitized' || f.status === 'Unresolved').map(f => f.name);
                  if (selectedChatFiles.length < eligible.length && eligible.length > 0) {
                    setSelectedChatFiles(eligible);
                  }
                  setChatInput(`Analyze all selected datasets in the workspace and generate a complete Relational Schema & Key Discovery Report. 1) Build a Markdown table listing every dataset, its row/column count, its Primary Key(s) [PK], and its Foreign Key(s) [FK] with the exact target file and column they connect to. 2) Include a Mermaid ER/flowchart diagram (using \`\`\`mermaid flowchart LR\`\`\`) visually connecting the files via their Primary and Foreign Keys. 3) Plot a bar chart of total records by dataset.`);
                  setTimeout(() => {
                    document.getElementById('send-chat-btn')?.click();
                  }, 120);
                }}
                className="text-[10px] bg-emerald-950/50 hover:bg-emerald-900/70 text-emerald-300 border border-emerald-700/50 px-3 py-1.5 rounded-full transition-all shadow-sm flex items-center gap-1 font-bold"
                title="Automatically discover Primary Keys, Foreign Keys, and Relational Links across all workspace files!"
              >
                <Database className="w-3 h-3" /> Schema & PK/FK Map
              </button>

              {suggestedQuestions.map((suggestion, sIdx) => (
                <button
                  key={sIdx}
                  onClick={() => {
                    setChatInput(suggestion);
                    setTimeout(() => {
                      document.getElementById('send-chat-btn').click();
                    }, 100);
                  }}
                  className="text-[11px] bg-slate-800 hover:bg-cyan-900/50 text-slate-300 hover:text-cyan-300 border border-slate-700 hover:border-cyan-700 px-3.5 py-2 rounded-xl transition-all text-left leading-relaxed max-w-full shadow-sm"
                >
                  {suggestion}
                </button>
              ))}
            </div>
          )}

          <div className="relative">
            <input type="text" value={chatInput} onChange={(e) => setChatInput(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && handleSendMessage()} placeholder="Ask for trends, top metrics, or specific charts..." className="w-full bg-slate-950 border border-slate-700 hover:border-slate-600 rounded-xl pl-4 pr-10 py-3.5 text-xs text-slate-200 outline-none focus:border-cyan-500 focus:ring-1 focus:ring-cyan-500 transition-all shadow-inner" />
            <button id="send-chat-btn" onClick={handleSendMessage} className="absolute right-3 top-3 text-slate-500 hover:text-cyan-400 p-1 transition-colors"><Send className="w-4 h-4" /></button>
          </div>
        </div>
      </div>

      {/* --- MINIMIZED WINDOW DOCK --- */}
      {openWindows.some(w => w.isMinimized) && (
        <div className="absolute bottom-4 left-1/2 -translate-x-1/2 flex gap-3 z-50">
          {openWindows.filter(w => w.isMinimized).map(win => (
            <div key={win.id} className="bg-slate-900 border border-slate-700 shadow-2xl rounded-lg px-4 py-2 flex items-center gap-3 animate-in slide-in-from-bottom-4">
              <Database className="w-3.5 h-3.5 text-cyan-500" />
              <span className="text-xs font-semibold text-slate-300 truncate max-w-[150px]">{win.filename}</span>
              <button onClick={() => toggleMinimize(win.id)} className="p-1 text-slate-400 hover:text-white transition-colors ml-2"><Maximize2 className="w-3.5 h-3.5" /></button>
              <button onClick={() => closeWindow(win.id)} className="p-1 text-slate-400 hover:text-red-400 transition-colors"><XCircle className="w-3.5 h-3.5" /></button>
            </div>
          ))}
        </div>
      )}

    </div>
  );
}
