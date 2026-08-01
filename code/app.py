import json
import os
import re
import tempfile
from io import BytesIO
from typing import Any, Dict, List

import pandas as pd
from flask import Flask, jsonify, render_template, request
from langgraph.graph import END, StateGraph
from typing_extensions import TypedDict

from dotenv import load_dotenv

load_dotenv(dotenv_path=os.path.join(os.path.dirname(__file__), '.env'))

API_KEY = os.getenv('OPENAI_API_KEY') or os.getenv('DEEPSEEK_API_KEY') or os.getenv('LLM_API_KEY')
API_BASE_URL = os.getenv('OPENAI_BASE_URL') or os.getenv('DEEPSEEK_BASE_URL') or os.getenv('LLM_BASE_URL')
API_MODEL = os.getenv('OPENAI_MODEL') or os.getenv('DEEPSEEK_MODEL') or os.getenv('LLM_MODEL_ID') or 'deepseek-v4-flash'


class AnalysisState(TypedDict, total=False):
    file_name: str
    dataframe: Any
    summary: Dict[str, Any]
    chart_config: Dict[str, Any]
    report: str
    ai_used: bool
    chart_configs: List[Dict[str, Any]]


def _load_excel(file_storage) -> pd.DataFrame:
    if file_storage is None:
        raise ValueError('请上传 Excel 文件')
    data = file_storage.read()
    if not data:
        raise ValueError('上传文件为空')

    with tempfile.NamedTemporaryFile(suffix='.xlsx', delete=False) as tmp:
        tmp.write(data)
        temp_path = tmp.name

    try:
        return pd.read_excel(temp_path)
    finally:
        if os.path.exists(temp_path):
            os.remove(temp_path)


def _summarize_dataframe(df: pd.DataFrame) -> Dict[str, Any]:
    summary = {
        'rows': int(len(df)),
        'columns': list(df.columns),
        'dtypes': {col: str(dtype) for col, dtype in df.dtypes.items()},
    }

    numeric_columns = df.select_dtypes(include=['number']).columns.tolist()
    if numeric_columns:
        summary['numeric_columns'] = numeric_columns
        summary['descriptive_stats'] = df[numeric_columns].describe().to_dict(orient='records')

    categorical_columns = [col for col in df.columns if col not in numeric_columns]
    if categorical_columns:
        summary['categorical_columns'] = categorical_columns
        summary['value_counts'] = {
            col: df[col].value_counts(dropna=False).head(10).to_dict() for col in categorical_columns
        }

    return summary


def _is_date_like(series: pd.Series) -> bool:
    if series.empty:
        return False
    try:
        parsed = pd.to_datetime(series.dropna(), errors='coerce')
        return parsed.notna().sum() > 0
    except Exception:
        return False


def _infer_category_axis(df: pd.DataFrame) -> str:
    for col in df.columns:
        if col.lower() in {'date', 'time', 'datetime', 'month', 'day'} or pd.api.types.is_datetime64_any_dtype(df[col]):
            return col
    for col in df.columns:
        if _is_date_like(df[col]):
            return col
    return df.columns[0] if len(df.columns) > 0 else 'index'


def _extract_chart_plan(report: str) -> List[Dict[str, Any]]:
    if not report:
        return []

    matches = re.findall(r'```json\s*(.*?)\s*```', report, flags=re.DOTALL | re.IGNORECASE)
    if not matches:
        return []

    try:
        data = json.loads(matches[-1])
    except Exception:
        return []

    plan = data.get('chart_plan') if isinstance(data, dict) else None
    if not isinstance(plan, list):
        return []

    return [
        {
            'title': str(item.get('title') or '图表'),
            'x_axis': str(item.get('x_axis') or ''),
            'y_axes': [str(y) for y in item.get('y_axes', []) if str(y)],
            'chart_type': str(item.get('chart_type') or 'bar'),
            'reason': str(item.get('reason') or ''),
        }
        for item in plan
        if isinstance(item, dict)
    ]


def _select_axis_label(df: pd.DataFrame, column_name: str) -> str:
    if not column_name:
        return _infer_category_axis(df)
    normalized = column_name.lower()
    if normalized in {'date', 'time', 'datetime', 'month', 'day'}:
        return column_name
    if column_name in df.columns:
        return column_name
    for col in df.columns:
        if col.lower() == normalized:
            return col
    return _infer_category_axis(df)


def _build_chart_config(df: pd.DataFrame, report: str = '') -> Dict[str, Any]:
    numeric_columns = df.select_dtypes(include=['number']).columns.tolist()
    if not numeric_columns:
        return {
            'title': '数据概览',
            'type': 'bar',
            'tooltip': {'trigger': 'axis'},
            'xAxis': {'type': 'category', 'data': []},
            'yAxis': {'type': 'value'},
            'series': []
        }

    plan = _extract_chart_plan(report)
    selected_plan = plan[0] if plan else None
    target = selected_plan['y_axes'][0] if selected_plan and selected_plan.get('y_axes') else numeric_columns[0]
    if target not in df.columns:
        target = numeric_columns[0]

    x_label = _select_axis_label(df, selected_plan.get('x_axis') if selected_plan else '')
    values = df[target].fillna(0).astype(float).tolist()
    labels = [str(v) for v in df[x_label].fillna('未知').tolist()]
    preview_count = min(20, len(labels))
    chart_type = 'line' if x_label.lower() in {'date', 'time', 'datetime', 'month', 'day'} else 'bar'
    if selected_plan and selected_plan.get('chart_type') in {'line', 'bar', 'scatter'}:
        chart_type = selected_plan['chart_type']

    return {
        'title': {'text': selected_plan['title'] if selected_plan else f'{target} 分布', 'left': 'center'},
        'tooltip': {'trigger': 'axis'},
        'grid': {'left': '3%', 'right': '4%', 'bottom': '3%', 'containLabel': True},
        'xAxis': {'type': 'category', 'name': x_label, 'data': labels[:preview_count]},
        'yAxis': {'type': 'value', 'name': target},
        'series': [{'name': target, 'type': chart_type, 'data': values[:preview_count]}],
    }


def _build_multiple_chart_configs(df: pd.DataFrame, report: str) -> List[Dict[str, Any]]:
    numeric_columns = df.select_dtypes(include=['number']).columns.tolist()
    if not numeric_columns:
        return []

    report_plan = _extract_chart_plan(report)
    preview_count = min(20, len(df))
    x_label = _infer_category_axis(df)
    labels = [str(v) for v in df[x_label].fillna('未知').tolist()[:preview_count]]
    configs = []

    if report_plan:
        for idx, plan in enumerate(report_plan[:3]):
            y_axes = [axis for axis in plan.get('y_axes', []) if axis in df.columns]
            if not y_axes:
                y_axes = [numeric_columns[0]]
            axis_label = _select_axis_label(df, plan.get('x_axis'))
            chart_type = 'line' if axis_label.lower() in {'date', 'time', 'datetime', 'month', 'day'} else 'bar'
            if plan.get('chart_type') in {'line', 'bar', 'scatter'}:
                chart_type = plan['chart_type']
            series = []
            for y_axis in y_axes[:2]:
                series.append({
                    'name': y_axis,
                    'type': chart_type,
                    'data': df[y_axis].fillna(0).astype(float).tolist()[:preview_count],
                })
            configs.append({
                'title': {'text': plan.get('title') or f'{y_axes[0]} 分析', 'left': 'center'},
                'tooltip': {'trigger': 'axis'},
                'xAxis': {'type': 'category', 'name': axis_label, 'data': labels},
                'yAxis': {'type': 'value', 'name': ', '.join(y_axes)},
                'series': series,
            })
        if configs:
            return configs

    primary_col = numeric_columns[0]
    primary_series = df[primary_col].fillna(0).astype(float).tolist()[:preview_count]
    configs.append({
        'title': {'text': f'{primary_col} 趋势', 'left': 'center'},
        'tooltip': {'trigger': 'axis'},
        'xAxis': {'type': 'category', 'name': x_label, 'data': labels},
        'yAxis': {'type': 'value', 'name': primary_col},
        'series': [{'name': primary_col, 'type': 'line', 'data': primary_series}],
    })

    if len(numeric_columns) > 1:
        second_col = numeric_columns[1]
        configs.append({
            'title': {'text': f'{primary_col} 与 {second_col} 对比', 'left': 'center'},
            'tooltip': {'trigger': 'axis'},
            'xAxis': {'type': 'category', 'name': x_label, 'data': labels},
            'yAxis': {'type': 'value', 'name': f'{primary_col}/{second_col}'},
            'series': [
                {'name': primary_col, 'type': 'bar', 'data': df[primary_col].fillna(0).astype(float).tolist()[:preview_count]},
                {'name': second_col, 'type': 'bar', 'data': df[second_col].fillna(0).astype(float).tolist()[:preview_count]},
            ],
        })

    if '异常' in report or '波动' in report or '趋势' in report:
        top_col = numeric_columns[0]
        top_vals = df[top_col].fillna(0).astype(float)
        configs.append({
            'title': {'text': f'{top_col} 分布概览', 'left': 'center'},
            'tooltip': {'trigger': 'axis'},
            'xAxis': {'type': 'category', 'name': x_label, 'data': labels},
            'yAxis': {'type': 'value', 'name': top_col},
            'series': [{'name': top_col, 'type': 'bar', 'data': top_vals.tolist()[:preview_count]}],
        })

    return configs[:3]


def _call_llm_for_report(df: pd.DataFrame, summary: Dict[str, Any], chart_config: Dict[str, Any]) -> str:
    if not API_KEY:
        return ''

    try:
        import requests
    except Exception:
        return ''

    payload = {
        'model': API_MODEL,
        'messages': [
            {
                'role': 'system',
                'content': '你是一名专业数据分析师，请基于给定的表格数据生成一段结构化、专业且简洁的分析报告。报告必须包含“分析背景与目标”“关键发现”“统计计算、趋势识别与对比分析”“异常检测”“结论”。同时请在报告结尾附上一个 JSON 图表计划，格式为 ```json\n{"chart_plan":[{"title":"...","x_axis":"...","y_axes":["..."],"chart_type":"line|bar","reason":"..."}]}\n```。请严格基于数据内容输出中文分析报告，避免空泛措辞。'
            },
            {
                'role': 'user',
                'content': json.dumps({
                    'summary': summary,
                    'columns': df.columns.tolist(),
                    'sample_rows': df.head(10).to_dict(orient='records'),
                    'chart_config': chart_config,
                    'instruction': '请优先提取与关键发现最相关的字段，生成清晰的图表计划，并且图表需要包含明确的横轴和纵轴名称。'
                }, ensure_ascii=False),
            }
        ],
        'temperature': 0.2,
    }

    headers = {
        'Authorization': f'Bearer {API_KEY}',
        'Content-Type': 'application/json',
    }
    if API_BASE_URL:
        url = f'{API_BASE_URL.rstrip("/")}/chat/completions'
    else:
        url = 'https://api.openai.com/v1/chat/completions'

    try:
        response = requests.post(url, headers=headers, json=payload, timeout=30)
        if response.status_code == 200:
            data = response.json()
            return data.get('choices', [{}])[0].get('message', {}).get('content', '').strip()
    except requests.exceptions.Timeout:
        return ''
    except requests.exceptions.RequestException:
        return ''

    return ''


def _prepare_report_for_display(report: str) -> str:
    if not report:
        return ''

    cleaned = re.sub(r'```(?:json)?\s*.*?```', '', report, flags=re.DOTALL | re.IGNORECASE)
    cleaned = re.sub(r'\n{3,}', '\n\n', cleaned).strip()
    return cleaned


def _build_report(df: pd.DataFrame, summary: Dict[str, Any], chart_config: Dict[str, Any]) -> tuple[str, bool]:
    ai_report = _call_llm_for_report(df, summary, chart_config)
    if ai_report:
        return _prepare_report_for_display(ai_report), True

    report_lines = [
        '# 数据分析报告',
        '',
        '## 分析背景与目标',
        '本报告基于上传的 Excel 数据，围绕关键指标的变化趋势、结构性特征与异常点进行分析。',
        '',
        '## 关键发现',
        '- 由于当前环境未成功调用 AI 服务，报告已退化为基础摘要版本。',
        '',
        '## 统计计算',
        '- 请配置可用的 AI 接口凭证后，系统将生成更完整的专业报告。',
        '',
        '## 趋势识别',
        '- 该部分将由 AI 根据数据内容进行更细致的判断。',
        '',
        '## 异常检测',
        '- 该部分将由 AI 根据数据内容进行更细致的判断。',
        '',
        '## 结论',
        '当前报告仅提供基础说明，完整分析需依赖 AI 服务。',
    ]
    return '\n'.join(report_lines), False


def _build_graph():
    workflow = StateGraph(AnalysisState)
    workflow.add_node('load_data', lambda state: state)
    workflow.add_node('summarize', lambda state: {**state, 'summary': _summarize_dataframe(state['dataframe'])})
    workflow.add_node('chart', lambda state: {**state, 'chart_config': _build_chart_config(state['dataframe'])})

    def report_node(state):
        report, ai_used = _build_report(state['dataframe'], state['summary'], state['chart_config'])
        chart_configs = _build_multiple_chart_configs(state['dataframe'], report)
        return {**state, 'report': report, 'ai_used': ai_used, 'chart_configs': chart_configs}

    workflow.add_node('report', report_node)

    workflow.set_entry_point('load_data')
    workflow.add_edge('load_data', 'summarize')
    workflow.add_edge('summarize', 'chart')
    workflow.add_edge('chart', 'report')
    workflow.add_edge('report', END)
    return workflow.compile()


app = Flask(__name__, template_folder='templates', static_folder='static')
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024


@app.get('/health')
def health():
    return jsonify({'status': 'ok'})


@app.get('/')
def index():
    return render_template('index.html')


@app.post('/analyze')
def analyze():
    try:
        df = _load_excel(request.files.get('file'))
        graph = _build_graph()
        state = graph.invoke({
            'file_name': request.files.get('file').filename,
            'dataframe': df,
        })
        return jsonify({
            'file_name': state.get('file_name'),
            'summary': state.get('summary', {}),
            'chart_config': state.get('chart_config', {}),
            'chart_configs': state.get('chart_configs', [state.get('chart_config', {})]),
            'report': state.get('report', ''),
            'ai_used': bool(state.get('ai_used', False)),
        })
    except Exception as exc:
        return jsonify({'error': str(exc)}), 400


def create_app():
    return app


if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5000)
