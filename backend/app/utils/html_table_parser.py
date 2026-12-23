import re
from typing import List, Dict, Any

class HTMLTableParser:
    """HTML表格解析器"""
    
    @staticmethod
    def parse_table_content(content: str) -> List[Dict[str, Any]]:
        """解析HTML表格内容，提取参数信息"""
        params = []
        
        # 查找所有参数行
        pattern = r'<tr key=\d+-\d+>(.*?)</tr>'
        rows = re.findall(pattern, content)
        
        for row in rows:
            param = HTMLTableParser._parse_row(row)
            if param:
                params.append(param)
        
        return params
    
    @staticmethod
    def _parse_row(row: str) -> Dict[str, Any]:
        """解析单行参数"""
        # 提取所有td内容
        tds = re.findall(r'<td key=\d+>(.*?)</td>', row)
        
        if len(tds) < 3:
            return None
        
        # 从第一个td中提取参数名
        first_td = tds[0]
        # 提取参数名 - 使用更简单的方法
        param_name = ""
        
        # 尝试提取所有span中的内容
        spans = re.findall(r'<span[^>]*>([^<]+)</span>', first_td)
        if spans:
            # 取最后一个非空的span内容
            for span in reversed(spans):
                if span.strip():
                    param_name = span.strip()
                    break
        
        # 如果span提取失败，尝试直接提取文本内容
        if not param_name:
            text_match = re.search(r'>([^<]+)<', first_td)
            if text_match:
                param_name = text_match.group(1).strip()
        
        if not param_name:
            return None
        
        # 从第二个td中提取类型
        second_td = tds[1]
        type_match = re.search(r'<span>([^<]+)</span>', second_td)
        param_type = type_match.group(1).strip() if type_match else "string"
        
        # 从第三个td中提取是否必填
        third_td = tds[2]
        is_required = third_td.strip()
        
        # 从第五个td中提取描述
        param_desc = ""
        if len(tds) > 4:
            fifth_td = tds[4]
            desc_match = re.search(r'<span[^>]*>([^<]+)</span>', fifth_td)
            param_desc = desc_match.group(1).strip() if desc_match else ""
        
        return {
            "name": param_name,
            "type": param_type,
            "required": is_required == "必须" or is_required == "是",
            "description": param_desc
        }
