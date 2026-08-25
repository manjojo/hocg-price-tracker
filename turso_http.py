"""
Turso를 순수 HTTP(requests)로 호출하는 경량 클라이언트.
libsql 파이썬 패키지(Rust 네이티브 빌드)가 설치 안 되는 환경(Termux 등)에서 대신 사용.

기존 코드와 최대한 똑같이 쓸 수 있도록 설계:
    import turso_http as libsql
    conn = libsql.connect(database=..., auth_token=...)
    conn.execute(sql, args).fetchall() / .fetchone()
    conn.commit()  # 이 클라이언트는 각 execute가 즉시 반영되므로 사실상 아무 동작 안 함
이렇게 import 한 줄만 바꾸면, 나머지 코드는 그대로 동작합니다.
"""

import time
import requests


def connect(database: str, auth_token: str):
    return Connection(database, auth_token)


class Connection:
    def __init__(self, database: str, auth_token: str):
        base = database.replace("libsql://", "https://").rstrip("/")
        self.url = f"{base}/v2/pipeline"
        self.session = requests.Session()
        self.session.headers.update({
            "Authorization": f"Bearer {auth_token}",
            "Content-Type": "application/json",
        })

    def execute(self, sql: str, args=None):
        payload = {
            "requests": [
                {
                    "type": "execute",
                    "stmt": {
                        "sql": sql,
                        "args": [_to_hrana_value(a) for a in (args or [])],
                    },
                },
                {"type": "close"},
            ]
        }

        last_error = None
        for attempt in range(4):  # 최대 4번 시도 (첫 시도 + 재시도 3번)
            try:
                res = self.session.post(self.url, json=payload, timeout=30)
                res.raise_for_status()
                data = res.json()
                break
            except (requests.exceptions.ConnectionError, requests.exceptions.Timeout) as e:
                last_error = e
                if attempt < 3:
                    time.sleep(1.5 * (attempt + 1))  # 점점 더 기다리며 재시도
                    continue
                raise last_error

        result_item = data["results"][0]
        if result_item["type"] == "error":
            raise ValueError(f"Turso HTTP error: {result_item['error']}")

        query_result = result_item["response"]["result"]
        cols = [c["name"] for c in query_result.get("cols", [])]
        rows = [
            tuple(_from_hrana_value(cell) for cell in row)
            for row in query_result.get("rows", [])
        ]
        return Result(cols, rows)

    def commit(self):
        # 이 HTTP 클라이언트는 각 execute() 요청이 바로 반영되는 방식이라 별도 커밋 불필요.
        # 기존 코드의 conn.commit() 호출과 호환되도록 빈 함수로 둠.
        pass

    def close(self):
        pass


class Result:
    def __init__(self, cols, rows):
        self.cols = cols
        self.rows = rows
        self._index = 0

    def fetchall(self):
        return self.rows

    def fetchone(self):
        if self._index >= len(self.rows):
            return None
        row = self.rows[self._index]
        self._index += 1
        return row

    def __iter__(self):
        return iter(self.rows)


def _to_hrana_value(v):
    if v is None:
        return {"type": "null"}
    if isinstance(v, bool):
        return {"type": "integer", "value": str(int(v))}
    if isinstance(v, int):
        return {"type": "integer", "value": str(v)}
    if isinstance(v, float):
        return {"type": "float", "value": v}
    return {"type": "text", "value": str(v)}


def _from_hrana_value(cell):
    t = cell.get("type")
    v = cell.get("value")
    if t == "null":
        return None
    if t == "integer":
        return int(v)
    if t == "float":
        return float(v)
    return v  # text, blob(base64 문자열 그대로) 등