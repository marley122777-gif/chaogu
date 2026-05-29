/* ============================================================
   缠论股票分析 - 前端交互
   ============================================================ */

const API_BASE = '';

// DOM元素
const stockCode = document.getElementById('stockCode');
const analyzeBtn = document.getElementById('analyzeBtn');
const statusSection = document.getElementById('statusSection');
const statusText = document.getElementById('statusText');
const progressBar = document.getElementById('progressBar');
const resultSection = document.getElementById('resultSection');
const chartImage = document.getElementById('chartImage');
const chartPlaceholder = document.getElementById('chartPlaceholder');
const plainReport = document.getElementById('plainReport');
const techReport = document.getElementById('techReport');
const downloadChart = document.getElementById('downloadChart');
const downloadReport = document.getElementById('downloadReport');
const newAnalysis = document.getElementById('newAnalysis');
const historySection = document.getElementById('historySection');
const historyList = document.getElementById('historyList');
const toast = document.getElementById('toast');

let currentResult = null;

// ==================== 初始化 ====================

document.addEventListener('DOMContentLoaded', () => {
    loadHistory();
    if (historyList.children.length > 0) {
        historySection.style.display = 'block';
    }

    // 回车键触发分析
    stockCode.addEventListener('keydown', (e) => {
        if (e.key === 'Enter') analyze();
    });

    // 分析按钮
    analyzeBtn.addEventListener('click', analyze);

    // 快捷代码
    document.querySelectorAll('.btn-quick').forEach(btn => {
        btn.addEventListener('click', () => {
            stockCode.value = btn.dataset.code;
            analyze();
        });
    });

    // 标签页切换
    document.querySelectorAll('.tab-btn').forEach(btn => {
        btn.addEventListener('click', () => {
            document.querySelectorAll('.tab-btn').forEach(b => b.classList.remove('active'));
            document.querySelectorAll('.tab-content').forEach(c => c.classList.remove('active'));
            btn.classList.add('active');
            document.getElementById(btn.dataset.tab + 'Tab').classList.add('active');
        });
    });

    // 下载按钮
    downloadChart.addEventListener('click', downloadChartImage);
    downloadReport.addEventListener('click', downloadReportFile);
    newAnalysis.addEventListener('click', resetAnalysis);
});

// ==================== 分析流程 ====================

async function analyze() {
    const code = stockCode.value.trim();
    if (!code) {
        showToast('请输入股票代码', 'error');
        return;
    }
    if (!/^\d{6}$/.test(code)) {
        showToast('股票代码应为6位数字', 'error');
        return;
    }

    // 显示进度
    analyzeBtn.disabled = true;
    resultSection.style.display = 'none';
    statusSection.style.display = 'block';
    progressBar.style.width = '0%';
    statusText.textContent = '正在获取数据...';

    // 模拟进度
    let progress = 0;
    const progressTimer = setInterval(() => {
        progress += Math.random() * 15;
        if (progress > 90) progress = 90;
        progressBar.style.width = progress + '%';
    }, 400);

    try {
        const response = await fetch(`${API_BASE}/api/analyze?code=${code}`);
        clearInterval(progressTimer);

        if (!response.ok) {
            const err = await response.json();
            throw new Error(err.error || '分析失败');
        }

        progressBar.style.width = '100%';
        statusText.textContent = '分析完成！';

        const data = await response.json();
        currentResult = data;

        // 短暂延迟后显示结果
        setTimeout(() => {
            statusSection.style.display = 'none';
            displayResult(data);
            saveToHistory(data);
            analyzeBtn.disabled = false;
        }, 600);

    } catch (error) {
        clearInterval(progressTimer);
        statusSection.style.display = 'none';
        analyzeBtn.disabled = false;
        showToast(error.message, 'error');
    }
}

function displayResult(data) {
    // 基本信息
    document.getElementById('stockCodeResult').textContent = data.code;
    document.getElementById('dateRange').textContent = data.dateRange;
    document.getElementById('klineCount').textContent = data.klineCount + '根';

    const changeEl = document.getElementById('changePct');
    changeEl.textContent = data.changePct;
    changeEl.className = data.changePct.startsWith('+') ? 'positive' : 'negative';

    // 图表
    chartImage.src = data.chartUrl;
    chartImage.style.display = 'block';
    chartPlaceholder.style.display = 'none';
    downloadChart.disabled = false;

    // 报告
    plainReport.textContent = data.plainReport;
    techReport.textContent = data.techReport;
    downloadReport.disabled = false;

    // 显示结果区域
    resultSection.style.display = 'block';
    resultSection.scrollIntoView({ behavior: 'smooth', block: 'start' });

    // 默认显示图表标签
    document.querySelectorAll('.tab-btn').forEach(b => b.classList.remove('active'));
    document.querySelectorAll('.tab-content').forEach(c => c.classList.remove('active'));
    document.querySelector('[data-tab="chart"]').classList.add('active');
    document.getElementById('chartTab').classList.add('active');
}

function resetAnalysis() {
    stockCode.value = '';
    resultSection.style.display = 'none';
    statusSection.style.display = 'none';
    chartImage.src = '';
    chartImage.style.display = 'none';
    chartPlaceholder.style.display = 'block';
    plainReport.innerHTML = '<div class="placeholder"><i class="fas fa-comments"></i><p>分析后将在此显示白话解读</p></div>';
    techReport.innerHTML = '<div class="placeholder"><i class="fas fa-file-alt"></i><p>分析后将在此显示技术报告</p></div>';
    downloadChart.disabled = true;
    downloadReport.disabled = true;
    currentResult = null;
    stockCode.focus();
    window.scrollTo({ top: 0, behavior: 'smooth' });
}

// ==================== 下载 ====================

function downloadChartImage() {
    if (!currentResult || !currentResult.chartUrl) return;
    const a = document.createElement('a');
    a.href = currentResult.chartUrl;
    a.download = `${currentResult.code}_缠论分析.png`;
    a.click();
    showToast('标注图下载中...', 'success');
}

function downloadReportFile() {
    if (!currentResult) return;
    const content = currentResult.plainReport + '\n\n' + currentResult.techReport;
    const blob = new Blob([content], { type: 'text/plain;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `${currentResult.code}_缠论报告.txt`;
    a.click();
    URL.revokeObjectURL(url);
    showToast('报告下载中...', 'success');
}

// ==================== 历史记录 ====================

function saveToHistory(data) {
    let history = [];
    try {
        history = JSON.parse(localStorage.getItem('chanlun_history') || '[]');
    } catch (e) {}

    // 去重
    history = history.filter(h => h.code !== data.code);
    history.unshift({
        code: data.code,
        dateRange: data.dateRange,
        changePct: data.changePct,
        time: new Date().toLocaleString('zh-CN'),
        chartUrl: data.chartUrl,
        plainReport: data.plainReport,
        techReport: data.techReport
    });

    // 最多保留20条
    if (history.length > 20) history = history.slice(0, 20);

    localStorage.setItem('chanlun_history', JSON.stringify(history));
    renderHistory(history);
}

function loadHistory() {
    let history = [];
    try {
        history = JSON.parse(localStorage.getItem('chanlun_history') || '[]');
    } catch (e) {}
    renderHistory(history);
}

function renderHistory(history) {
    historyList.innerHTML = '';
    if (history.length === 0) {
        historySection.style.display = 'none';
        return;
    }
    historySection.style.display = 'block';

    history.forEach((item, index) => {
        const div = document.createElement('div');
        div.className = 'history-item';
        div.innerHTML = `
            <span class="history-code">${item.code}</span>
            <span class="history-date">${item.time}</span>
            <span class="history-change ${item.changePct.startsWith('+') ? 'up' : 'down'}">${item.changePct}</span>
            <button class="history-delete" data-index="${index}">删除</button>
        `;

        // 点击查看
        div.addEventListener('click', (e) => {
            if (e.target.classList.contains('history-delete')) return;
            stockCode.value = item.code;
            currentResult = {
                code: item.code,
                dateRange: item.dateRange,
                changePct: item.changePct,
                chartUrl: item.chartUrl,
                plainReport: item.plainReport,
                techReport: item.techReport
            };
            displayResult(currentResult);
        });

        // 删除按钮
        div.querySelector('.history-delete').addEventListener('click', (e) => {
            e.stopPropagation();
            deleteHistory(index);
        });

        historyList.appendChild(div);
    });
}

function deleteHistory(index) {
    let history = [];
    try {
        history = JSON.parse(localStorage.getItem('chanlun_history') || '[]');
    } catch (e) {}
    history.splice(index, 1);
    localStorage.setItem('chanlun_history', JSON.stringify(history));
    renderHistory(history);
    showToast('已删除', 'info');
}

// ==================== Toast ====================

function showToast(message, type) {
    toast.textContent = message;
    toast.className = `toast ${type} show`;
    clearTimeout(toast._timeout);
    toast._timeout = setTimeout(() => {
        toast.classList.remove('show');
    }, 2500);
}