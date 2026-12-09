from pydantic import BaseModel


class BaseResponse[T](BaseModel):
    code: int
    message: str
    data: T | None = None
