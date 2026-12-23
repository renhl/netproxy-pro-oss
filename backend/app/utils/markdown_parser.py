import re
import json
from typing import List, Dict, Any, Optional
from dataclasses import dataclass

@dataclass
class ApiInterfaceData:
    """API接口数据结构"""
    name: str
    description: str = ""
    method: str = "GET"
    url: str = ""
    path: str = ""
    request_headers: Optional[Dict] = None
    request_params: Optional[Dict] = None
    request_body: str = ""
    request_body_type: str = "json"
    response_status: int = 200
    response_headers: Optional[Dict] = None
    response_body: str = ""
    category: str = ""
    tags: List[str] = None

    def __post_init__(self):
        if self.tags is None:
            self.tags = []
        if self.request_headers is None:
            self.request_headers = {}
        if self.request_params is None:
            self.request_params = {}
        if self.response_headers is None:
            self.response_headers = {}

class MarkdownApiParser:
    """Markdown API文档解析器"""
    
    def __init__(self):
        self.interfaces: List[ApiInterfaceData] = []
        self.current_interface: Optional[ApiInterfaceData] = None
        self.current_section: str = ""
        self._need_basic_info: bool = False
        
    def parse(self, content: str) -> List[ApiInterfaceData]:
        """解析Markdown内容"""
        self.interfaces = []
        self.current_interface = None
        self.current_section = ""
        
        lines = content.split('\n')
        
        for i, line in enumerate(lines):
            line = line.strip()
            
            # 跳过空行
            if not line:
                continue
                
            # 检测API接口标题 (## API名称 或 ### API名称)
            if self._is_api_title(line):
                self._save_current_interface()
                self._parse_api_title(line)
            # 检测基本信息
            elif self._is_basic_info_section(line):
                self.current_section = "basic_info"
            # 检测请求信息
            elif self._is_request_section(line):
                self.current_section = "request"
            # 检测响应信息
            elif self._is_response_section(line):
                self.current_section = "response"
            # 检测参数信息
            elif self._is_params_section(line):
                self.current_section = "params"
            # 检测示例信息
            elif self._is_example_section(line):
                self.current_section = "example"
            # 解析具体内容
            else:
                self._parse_line(line, lines, i)
        
        # 保存最后一个接口
        self._save_current_interface()
        
        return self.interfaces
    
    def _is_api_title(self, line: str) -> bool:
        """检测是否为API标题"""
        # 标准格式：## API名称 GET /path
        if (line.startswith('## ') or line.startswith('### ')) and (
            'GET' in line or 'POST' in line or 'PUT' in line or 
            'DELETE' in line or 'PATCH' in line or 'OPTIONS' in line
        ):
            return True
        
        # 新格式：## API名称 (不包含HTTP方法，需要后续解析)
        if line.startswith('## ') and not line.startswith('### '):
            # 检查是否包含常见的API相关关键词
            api_keywords = ['接口', 'API', '服务', '提交', '查询', '获取', '创建', '更新', '删除', '登录', '注册']
            return any(keyword in line for keyword in api_keywords)
        
        return False
    
    def _is_request_section(self, line: str) -> bool:
        """检测是否为请求部分"""
        return any(keyword in line.lower() for keyword in [
            '请求', 'request', '请求参数', 'request params'
        ])
    
    def _is_response_section(self, line: str) -> bool:
        """检测是否为响应部分"""
        return any(keyword in line.lower() for keyword in [
            '响应', 'response', '返回', '返回值'
        ])
    
    def _is_params_section(self, line: str) -> bool:
        """检测是否为参数部分"""
        return any(keyword in line.lower() for keyword in [
            '参数', 'params', '参数说明', '参数列表', 'body'
        ])
    
    def _is_example_section(self, line: str) -> bool:
        """检测是否为示例部分"""
        return any(keyword in line.lower() for keyword in [
            '示例', 'example', '例子', '调用示例'
        ])
    
    def _is_basic_info_section(self, line: str) -> bool:
        """检测是否为基本信息部分"""
        return line.strip() == "### 基本信息"
    
    def _parse_api_title(self, line: str):
        """解析API标题"""
        # 提取名称
        name = line.replace('##', '').replace('###', '').strip()
        
        # 初始化接口数据，方法和URL将在后续解析基本信息时填充
        self.current_interface = ApiInterfaceData(
            name=name,
            method="GET",  # 默认方法
            url="",
            path=""
        )
        
        # 标记需要解析基本信息
        self._need_basic_info = True
    
    def _extract_path(self, url: str) -> str:
        """从URL中提取路径"""
        if not url:
            return ""
        
        # 移除协议和域名，只保留路径
        if '://' in url:
            url = url.split('://', 1)[1]
        if '/' in url:
            url = '/' + url.split('/', 1)[1]
        else:
            url = '/'
            
        return url
    
    def _parse_line(self, line: str, lines: List[str], index: int):
        """解析具体行内容"""
        if not self.current_interface:
            return
        
        # 解析基本信息部分
        if self.current_section == "basic_info":
            self._parse_basic_info_line(line)
        # 解析HTML表格格式 - 优先处理
        elif '<td key=' in line and ('entity' in line or 'type' in line or 'uuid' in line):
            self._parse_html_table_line(line)
        # 解析代码块
        elif line.startswith('```'):
            self._parse_code_block(lines, index)
        # 解析表格 - 排除HTML表格
        elif '|' in line and line.count('|') >= 2 and '<td key=' not in line:
            self._parse_table_line(line)
        # 解析普通文本
        else:
            self._parse_text_line(line)
    
    def _parse_code_block(self, lines: List[str], start_index: int):
        """解析代码块"""
        if not self.current_interface:
            return
            
        # 找到代码块结束
        end_index = start_index + 1
        while end_index < len(lines) and not lines[end_index].strip().startswith('```'):
            end_index += 1
        
        # 提取代码内容
        code_lines = lines[start_index + 1:end_index]
        code_content = '\n'.join(code_lines)
        
        # 根据当前部分和代码内容类型判断
        if self.current_section == "request":
            if 'Content-Type' in code_content or 'application/json' in code_content:
                self.current_interface.request_headers = self._parse_headers(code_content)
            else:
                self.current_interface.request_body = code_content
                self.current_interface.request_body_type = self._detect_body_type(code_content)
        elif self.current_section == "response":
            if 'Content-Type' in code_content or 'application/json' in code_content:
                self.current_interface.response_headers = self._parse_headers(code_content)
            else:
                self.current_interface.response_body = code_content
    
    def _parse_table_line(self, line: str):
        """解析表格行"""
        if not self.current_interface:
            return
            
        # 解析标准Markdown表格
        cells = [cell.strip() for cell in line.split('|') if cell.strip()]
        if len(cells) >= 2:
            param_name = cells[0]
            param_type = cells[1] if len(cells) > 1 else "string"
            param_desc = cells[2] if len(cells) > 2 else ""
            
            # 跳过表头行
            if param_name in ['参数名', '参数', '字段', 'Field', 'Parameter', '参数名称', '名称']:
                return
            
            # 添加到请求参数
            if self.current_section == "params":
                self.current_interface.request_params[param_name] = {
                    "type": param_type,
                    "description": param_desc,
                    "required": "必填" in param_desc or "required" in param_desc.lower() or param_desc == "是" or "必须" in param_desc
                }
        
        # 解析HTML表格格式
        elif '<td key=' in line and ('entity' in line or 'type' in line or 'uuid' in line):
            self._parse_html_table_line(line)
    
    def _parse_html_table_line(self, line: str):
        """解析HTML表格行"""
        if not self.current_interface:
            return
        
        # 使用HTML表格解析器
        from .html_table_parser import HTMLTableParser
        
        params = HTMLTableParser.parse_table_content(line)
        
        # 添加到请求参数
        if self.current_section == "params":
            for param in params:
                self.current_interface.request_params[param["name"]] = {
                    "type": param["type"],
                    "description": param["description"],
                    "required": param["required"]
                }
    
    def _parse_basic_info_line(self, line: str):
        """解析基本信息行"""
        if not self.current_interface:
            return
        
        # 解析Path
        if line.startswith('**Path：**'):
            path = line.replace('**Path：**', '').strip()
            self.current_interface.path = path
            self.current_interface.url = path
        
        # 解析Method
        elif line.startswith('**Method：**'):
            method = line.replace('**Method：**', '').strip()
            self.current_interface.method = method
        
        # 解析接口描述
        elif line.startswith('**接口描述：**'):
            description = line.replace('**接口描述：**', '').strip()
            if description:
                self.current_interface.description = description
    
    def _parse_text_line(self, line: str):
        """解析普通文本行"""
        if not self.current_interface:
            return
            
        # 提取描述信息
        if self.current_section == "" and line and not line.startswith('#'):
            if not self.current_interface.description:
                self.current_interface.description = line
            else:
                self.current_interface.description += "\n" + line
    
    def _parse_headers(self, content: str) -> Dict[str, str]:
        """解析请求头"""
        headers = {}
        lines = content.split('\n')
        
        for line in lines:
            if ':' in line:
                key, value = line.split(':', 1)
                headers[key.strip()] = value.strip()
        
        return headers
    
    def _detect_body_type(self, content: str) -> str:
        """检测请求体类型"""
        try:
            json.loads(content)
            return "json"
        except:
            if '=' in content and '&' in content:
                return "form"
            return "raw"
    
    def _save_current_interface(self):
        """保存当前接口"""
        if self.current_interface:
            self.interfaces.append(self.current_interface)
            self.current_interface = None

class SwaggerApiParser:
    """Swagger/OpenAPI文档解析器"""
    
    def parse(self, content: str) -> List[ApiInterfaceData]:
        """解析Swagger/OpenAPI文档"""
        try:
            data = json.loads(content)
            interfaces = []
            
            if 'paths' in data:
                for path, methods in data['paths'].items():
                    for method, spec in methods.items():
                        if method.upper() in ['GET', 'POST', 'PUT', 'DELETE', 'PATCH', 'OPTIONS']:
                            interface = self._parse_swagger_interface(path, method.upper(), spec)
                            interfaces.append(interface)
            
            return interfaces
        except Exception as e:
            raise ValueError(f"解析Swagger文档失败: {str(e)}")
    
    def _parse_swagger_interface(self, path: str, method: str, spec: Dict) -> ApiInterfaceData:
        """解析单个Swagger接口"""
        interface = ApiInterfaceData(
            name=spec.get('summary', f"{method} {path}"),
            description=spec.get('description', ''),
            method=method,
            url=path,
            path=path
        )
        
        # 解析请求参数
        if 'parameters' in spec:
            for param in spec['parameters']:
                param_name = param.get('name', '')
                param_schema = param.get('schema', {})
                interface.request_params[param_name] = {
                    "type": param_schema.get('type', 'string'),
                    "description": param.get('description', ''),
                    "required": param.get('required', False)
                }
        
        # 解析请求体
        if 'requestBody' in spec:
            request_body = spec['requestBody']
            content = request_body.get('content', {})
            if 'application/json' in content:
                schema = content['application/json'].get('schema', {})
                interface.request_body_type = "json"
                interface.request_body = json.dumps(schema, indent=2)
        
        # 解析响应
        if 'responses' in spec:
            for status_code, response in spec['responses'].items():
                if status_code.isdigit():
                    interface.response_status = int(status_code)
                    content = response.get('content', {})
                    if 'application/json' in content:
                        schema = content['application/json'].get('schema', {})
                        interface.response_body = json.dumps(schema, indent=2)
                    break
        
        return interface

class PostmanApiParser:
    """Postman集合解析器"""
    
    def parse(self, content: str) -> List[ApiInterfaceData]:
        """解析Postman集合"""
        try:
            data = json.loads(content)
            interfaces = []
            
            if 'item' in data:
                interfaces.extend(self._parse_items(data['item']))
            
            return interfaces
        except Exception as e:
            raise ValueError(f"解析Postman集合失败: {str(e)}")
    
    def _parse_items(self, items: List[Dict]) -> List[ApiInterfaceData]:
        """递归解析Postman项目"""
        interfaces = []
        
        for item in items:
            if 'request' in item:
                # 这是一个请求项
                interface = self._parse_postman_request(item)
                interfaces.append(interface)
            elif 'item' in item:
                # 这是一个文件夹，递归解析
                interfaces.extend(self._parse_items(item['item']))
        
        return interfaces
    
    def _parse_postman_request(self, item: Dict) -> ApiInterfaceData:
        """解析Postman请求"""
        request = item['request']
        method = request.get('method', 'GET')
        url_info = request.get('url', {})
        
        # 构建URL
        if isinstance(url_info, str):
            url = url_info
        else:
            protocol = url_info.get('protocol', 'http')
            host = url_info.get('host', [])
            path = url_info.get('path', [])
            
            if isinstance(host, list):
                host = '.'.join(host)
            if isinstance(path, list):
                path = '/' + '/'.join(path)
            
            url = f"{protocol}://{host}{path}"
        
        interface = ApiInterfaceData(
            name=item.get('name', f"{method} {url}"),
            description=item.get('description', ''),
            method=method,
            url=url,
            path=self._extract_path(url)
        )
        
        # 解析请求头
        if 'header' in request:
            for header in request['header']:
                if header.get('enabled', True):
                    interface.request_headers[header['key']] = header['value']
        
        # 解析请求体
        if 'body' in request:
            body = request['body']
            if body.get('mode') == 'raw':
                interface.request_body = body.get('raw', '')
                interface.request_body_type = "raw"
            elif body.get('mode') == 'urlencoded':
                interface.request_body_type = "form"
                form_data = {}
                for param in body.get('urlencoded', []):
                    if param.get('enabled', True):
                        form_data[param['key']] = param['value']
                interface.request_body = json.dumps(form_data, indent=2)
        
        return interface
    
    def _extract_path(self, url: str) -> str:
        """从URL中提取路径"""
        if not url:
            return ""
        
        # 移除协议和域名，只保留路径
        if '://' in url:
            url = url.split('://', 1)[1]
        if '/' in url:
            url = '/' + url.split('/', 1)[1]
        else:
            url = '/'
            
        return url
