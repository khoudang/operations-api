import os
from typing import Annotated
from fastapi import FastAPI, Depends, HTTPException, Query, Response
from fastapi.responses import JSONResponse
from sqlalchemy import select, func, text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session
from .db import make_engine, Asset, WorkOrder
from .schemas import AssetCreate, AssetOut, AssetPatch, OrderCreate, OrderOut, OrderPatch, Status, Priority, Page, Error, RecordId, ID_MAX

def create_app(database_url=None):
    engine = make_engine(database_url or os.getenv('DATABASE_URL', 'sqlite:///operations.db'))
    app = FastAPI(responses={404: {'model': Error, 'description':'Record not found'}, 409: {'model':Error, 'description':'Unique key or foreign-key conflict; transaction rolled back'}, 503: {'model':Error, 'description':'Database unavailable or migrations required'}}, title='Operations API', version='0.1.0', description='Single-tenant asset and maintenance register. Local demonstration; no authentication or tenant isolation.')
    app.state.engine = engine

    def session():
        with Session(engine) as db:
            try:
                yield db
            except Exception:
                db.rollback()
                raise
    DB = Annotated[Session, Depends(session)]

    @app.exception_handler(IntegrityError)
    async def conflict(request, exc):
        return JSONResponse(status_code=409, content={'detail': 'Conflict: duplicate key or referenced record'})

    @app.exception_handler(SQLAlchemyError)
    async def unavailable(request, exc):
        return JSONResponse(status_code=503, content={'detail': 'Database unavailable'}, headers={'Retry-After': '3'})

    @app.get('/ready')
    def ready(db: DB):
        revision = db.execute(text('SELECT version_num FROM alembic_version')).scalar_one()
        if revision != '002': raise HTTPException(503, 'Database migration required')
        db.execute(select(Asset.id).limit(1))
        db.execute(select(WorkOrder.id).limit(1))
        return {'status': 'ready', 'revision': revision}

    @app.get('/health')
    def health(): return {'status': 'alive'}

    @app.post('/assets', response_model=AssetOut, status_code=201)
    def create_asset(body: AssetCreate, db: DB):
        asset = Asset(**body.model_dump())
        db.add(asset)
        db.commit()
        db.refresh(asset)
        return asset

    @app.get('/assets/{asset_id}', response_model=AssetOut)
    def get_asset(asset_id: RecordId, db: DB):
        asset = db.get(Asset, asset_id)
        if asset is None: raise HTTPException(404, 'Asset not found')
        return asset
    @app.get('/assets', response_model=Page[AssetOut])
    def list_assets(db: DB, limit: int = Query(20, ge=1, le=100), offset: int = Query(0, ge=0, le=ID_MAX), location: str | None = Query(None, max_length=120), q: str | None = Query(None, max_length=120)):
        query = select(Asset)
        if location is not None: query = query.where(Asset.location == location)
        if q is not None: query = query.where(Asset.name.contains(q, autoescape=True))
        total = db.scalar(select(func.count()).select_from(query.subquery()))
        items = db.scalars(query.order_by(Asset.id).offset(offset).limit(limit)).all()
        return {'items': [AssetOut.model_validate(item) for item in items], 'total': total, 'limit': limit, 'offset': offset}

    @app.patch('/assets/{asset_id}', response_model=AssetOut)
    def patch_asset(asset_id: RecordId, body: AssetPatch, db: DB):
        asset = get_asset(asset_id, db)
        for key, value in body.model_dump(exclude_unset=True).items(): setattr(asset, key, value)
        db.commit()
        db.refresh(asset)
        return asset

    @app.delete('/assets/{asset_id}', status_code=204)
    def delete_asset(asset_id: RecordId, db: DB):
        db.delete(get_asset(asset_id, db))
        db.commit()
        return Response(status_code=204)
    @app.post('/work-orders', response_model=OrderOut, status_code=201)
    def create_order(body: OrderCreate, db: DB):
        order = WorkOrder(**body.model_dump())
        db.add(order)
        db.commit()
        db.refresh(order)
        return order

    @app.get('/work-orders/{order_id}', response_model=OrderOut)
    def get_order(order_id: RecordId, db: DB):
        order = db.get(WorkOrder, order_id)
        if order is None: raise HTTPException(404, 'Work order not found')
        return order
    @app.get('/work-orders', response_model=Page[OrderOut])
    def list_orders(db: DB, limit: int = Query(20, ge=1, le=100), offset: int = Query(0, ge=0, le=ID_MAX), asset_id: int | None = Query(None, ge=1, le=ID_MAX), status: Status | None = None, priority: Priority | None = None):
        query = select(WorkOrder)
        if asset_id is not None: query = query.where(WorkOrder.asset_id == asset_id)
        if status is not None: query = query.where(WorkOrder.status == status)
        if priority is not None: query = query.where(WorkOrder.priority == priority)
        total = db.scalar(select(func.count()).select_from(query.subquery()))
        items = db.scalars(query.order_by(WorkOrder.id).offset(offset).limit(limit)).all()
        return {'items': [OrderOut.model_validate(item) for item in items], 'total': total, 'limit': limit, 'offset': offset}

    @app.patch('/work-orders/{order_id}', response_model=OrderOut)
    def patch_order(order_id: RecordId, body: OrderPatch, db: DB):
        order = get_order(order_id, db)
        for key, value in body.model_dump(exclude_unset=True).items(): setattr(order, key, value)
        db.commit()
        db.refresh(order)
        return order

    @app.delete('/work-orders/{order_id}', status_code=204)
    def delete_order(order_id: RecordId, db: DB):
        db.delete(get_order(order_id, db))
        db.commit()
        return Response(status_code=204)
    return app

app = create_app()
