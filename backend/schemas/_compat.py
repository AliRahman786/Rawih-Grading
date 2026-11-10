from typing import Any

try:
    import pydantic
    from pydantic import BaseModel as _PydanticBaseModel, Field

    IS_PYDANTIC_V2 = hasattr(_PydanticBaseModel, "model_dump")

    if IS_PYDANTIC_V2:
        from pydantic import ConfigDict
    else:
        def ConfigDict(**kwargs: Any) -> dict[str, Any]:
            return kwargs

    try:
        from pydantic import EmailStr
    except ImportError:
        EmailStr = str  # type: ignore

    if IS_PYDANTIC_V2:
        class BaseModel(_PydanticBaseModel):
            model_config = ConfigDict(from_attributes=True, arbitrary_types_allowed=True)
    else:
        class BaseModel(_PydanticBaseModel):  # type: ignore[no-redef]
            class Config:
                orm_mode = True
                arbitrary_types_allowed = True

            def model_dump(self, **kwargs: Any) -> dict[str, Any]:
                return self.dict(**kwargs)

            @classmethod
            def model_validate(cls, obj: Any, **kwargs: Any) -> Any:
                if isinstance(obj, cls):
                    return obj
                if isinstance(obj, dict):
                    return cls.parse_obj(obj)
                return cls.from_orm(obj)

except ImportError:
    IS_PYDANTIC_V2 = False
    EmailStr = str  # type: ignore

    class BaseModel:  # type: ignore[no-redef]
        def __init__(self, **kwargs: Any):
            for k, v in kwargs.items():
                setattr(self, k, v)

        def model_dump(self, **kwargs: Any) -> dict[str, Any]:
            return dict(self.__dict__)

        def dict(self, **kwargs: Any) -> dict[str, Any]:
            return dict(self.__dict__)

        @classmethod
        def model_validate(cls, obj: Any, **kwargs: Any) -> Any:
            if isinstance(obj, cls):
                return obj
            if isinstance(obj, dict):
                return cls(**obj)
            return obj

    def Field(default: Any = None, default_factory: Any = None, **kwargs: Any) -> Any:
        return default_factory() if default_factory is not None else default

    def ConfigDict(**kwargs: Any) -> dict[str, Any]:
        return kwargs
