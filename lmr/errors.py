"""统一退出码与异常。

退出码是宿主判断结果的唯一依据，错误信息只写标准错误，且不得包含
记忆正文或命中的凭据原值。
"""

EXIT_OK = 0
EXIT_VALIDATION = 2
EXIT_NOT_FOUND = 3
EXIT_INTERNAL = 4
EXIT_CREDENTIAL = 5
EXIT_INTEGRITY = 6
EXIT_BLOCKED = 7
# 环境自检未通过：不是数据坏了，是这台机器还跑不起来（缺目录/缺索引/缺运行环境）。
EXIT_UNHEALTHY = 8


class MemError(Exception):
    exit_code = EXIT_INTERNAL

    def __init__(self, message):
        super().__init__(message)
        self.message = message


class ValidationError(MemError):
    exit_code = EXIT_VALIDATION


class FrontmatterError(ValidationError):
    pass


class NotFoundError(MemError):
    exit_code = EXIT_NOT_FOUND


class InternalError(MemError):
    exit_code = EXIT_INTERNAL


class CredentialError(MemError):
    """凭据类失败：钥匙错误、过期、已消耗、被锁定。"""

    exit_code = EXIT_CREDENTIAL


class IntegrityError(MemError):
    """完整性类失败：指纹不一致、条目数对不上、密文被改动。"""

    exit_code = EXIT_INTEGRITY


class BlockedError(MemError):
    """流程被人工确认环节阻断：存在未复核产物。"""

    exit_code = EXIT_BLOCKED
