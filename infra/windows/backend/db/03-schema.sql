-- Sales Intelligence: the complete database schema (tables, indexes, constraints), as plain SQL.
-- Generated 2026-12-01 from the migrations, up to revision f1c8a4d6e2b3.
--
-- Run as the owner login (sales_intel), connected to the sales_intel database, AFTER
-- 01-create-role-and-database.sql and 02-extensions.sql. Run it once, on an empty database.
-- It records revision f1c8a4d6e2b3, so later releases update the tables with
-- "python -m alembic upgrade head" (install-backend.ps1 does this).
--
-- This file and the migrations produce the same schema; use one or the other, not both.

BEGIN;
--
-- PostgreSQL database dump
--


-- Dumped from database version 16.16 (Debian 16.16-1.pgdg12+1)
-- Dumped by pg_dump version 16.16 (Debian 16.16-1.pgdg12+1)

SET statement_timeout = 0;
SET lock_timeout = 0;
SET idle_in_transaction_session_timeout = 0;
SET client_encoding = 'UTF8';
SET standard_conforming_strings = on;
SELECT pg_catalog.set_config('search_path', '', false);
SET check_function_bodies = false;
SET xmloption = content;
SET client_min_messages = warning;
SET row_security = off;

--
-- Name: pg_stat_statements; Type: EXTENSION; Schema: -; Owner: -
--



--
-- Name: EXTENSION pg_stat_statements; Type: COMMENT; Schema: -; Owner: -
--



--
-- Name: pg_trgm; Type: EXTENSION; Schema: -; Owner: -
--



--
-- Name: EXTENSION pg_trgm; Type: COMMENT; Schema: -; Owner: -
--



--
-- Name: vector; Type: EXTENSION; Schema: -; Owner: -
--



--
-- Name: EXTENSION vector; Type: COMMENT; Schema: -; Owner: -
--



SET default_tablespace = '';

SET default_table_access_method = heap;

--
-- Name: access_requests; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.access_requests (
    id uuid NOT NULL,
    organization_id uuid NOT NULL,
    email character varying(255) NOT NULL,
    display_name character varying(255),
    firebase_uid character varying(128),
    message text,
    status character varying(20) DEFAULT 'pending'::character varying NOT NULL,
    requested_at timestamp with time zone NOT NULL,
    notified_at timestamp with time zone,
    notify_error character varying(300),
    decided_by uuid,
    decided_at timestamp with time zone,
    CONSTRAINT ck_access_requests_status CHECK (((status)::text = ANY ((ARRAY['pending'::character varying, 'approved'::character varying, 'dismissed'::character varying])::text[])))
);


--
-- Name: activity_log; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.activity_log (
    id uuid NOT NULL,
    organization_id uuid NOT NULL,
    entity_type character varying(30) NOT NULL,
    entity_id uuid NOT NULL,
    action character varying(20) NOT NULL,
    summary character varying(400) NOT NULL,
    before jsonb,
    after jsonb,
    user_id uuid,
    created_at timestamp with time zone NOT NULL
);


--
-- Name: alembic_version; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.alembic_version (
    version_num character varying(32) NOT NULL
);


--
-- Name: api_usage; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.api_usage (
    id uuid NOT NULL,
    created_at timestamp with time zone NOT NULL,
    organization_id uuid,
    job_id uuid,
    run_id uuid,
    company_id uuid,
    opportunity_id uuid,
    provider character varying(20) NOT NULL,
    kind character varying(10) NOT NULL,
    model character varying(100),
    task character varying(60) NOT NULL,
    status character varying(10) NOT NULL,
    tokens_in integer,
    tokens_out integer,
    units integer,
    latency_ms integer,
    est_cost_usd double precision,
    cached_tokens integer,
    thinking_tokens integer,
    error character varying(200),
    user_id uuid,
    CONSTRAINT ck_api_usage_kind CHECK (((kind)::text = ANY ((ARRAY['llm'::character varying, 'search'::character varying, 'credits'::character varying, 'embedding'::character varying])::text[]))),
    CONSTRAINT ck_api_usage_status CHECK (((status)::text = ANY ((ARRAY['ok'::character varying, 'error'::character varying])::text[])))
);


--
-- Name: companies; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.companies (
    id uuid NOT NULL,
    organization_id uuid NOT NULL,
    name character varying(255) NOT NULL,
    domain character varying(255),
    industry character varying(255),
    employee_count_range character varying(50),
    description character varying,
    source_ingestion_run_id uuid,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    enrichment_status character varying(20) DEFAULT 'never_enriched'::character varying NOT NULL,
    needs_review boolean DEFAULT false NOT NULL,
    needs_review_reason character varying(255),
    last_enriched_at timestamp with time zone,
    enrichment_error character varying,
    field_provenance jsonb,
    criteria jsonb DEFAULT '[]'::jsonb NOT NULL,
    dismissed_at timestamp with time zone,
    dismissed_reason character varying(30),
    dismissed_note character varying(500),
    discovery_evidence jsonb,
    CONSTRAINT ck_companies_enrichment_status CHECK (((enrichment_status)::text = ANY ((ARRAY['never_enriched'::character varying, 'pending'::character varying, 'enriched'::character varying, 'failed'::character varying])::text[])))
);


--
-- Name: company_opportunities; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.company_opportunities (
    id uuid NOT NULL,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    organization_id uuid NOT NULL,
    company_id uuid NOT NULL,
    area_key character varying(120) NOT NULL,
    area_label character varying(200) NOT NULL,
    origin character varying(20) NOT NULL,
    status character varying(12) NOT NULL,
    industry_context character varying(255),
    created_by_run_id uuid,
    suggestion_reason character varying(500),
    research_log jsonb,
    suggestion_source character varying(20),
    suggestion_rank integer,
    suggestion_focus character varying(64),
    suggestion_knowledge_refs jsonb,
    suggestion_prompt_version character varying(20),
    CONSTRAINT ck_company_opportunities_status CHECK (((status)::text = ANY ((ARRAY['suggested'::character varying, 'active'::character varying, 'archived'::character varying])::text[]))),
    CONSTRAINT ck_company_opportunities_suggestion_source CHECK (((suggestion_source)::text = ANY ((ARRAY['searched'::character varying, 'evidence'::character varying, 'next_best'::character varying])::text[])))
);


--
-- Name: company_snapshots; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.company_snapshots (
    id uuid NOT NULL,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    organization_id uuid NOT NULL,
    domain character varying(255) NOT NULL,
    name character varying(255) NOT NULL,
    summary jsonb NOT NULL,
    sources jsonb NOT NULL,
    offerings_hash character varying(64) NOT NULL,
    model_used character varying(50),
    prompt_version character varying(20)
);


--
-- Name: contact_channels; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.contact_channels (
    id uuid NOT NULL,
    contact_id uuid NOT NULL,
    channel_type character varying(20) NOT NULL,
    value character varying(255) NOT NULL,
    verification_status character varying(20) DEFAULT 'unverified'::character varying NOT NULL,
    source character varying(100),
    created_at timestamp with time zone NOT NULL,
    CONSTRAINT ck_contact_channels_channel_type CHECK (((channel_type)::text = ANY ((ARRAY['email'::character varying, 'phone'::character varying, 'linkedin'::character varying])::text[]))),
    CONSTRAINT ck_contact_channels_verification_status CHECK (((verification_status)::text = ANY ((ARRAY['unverified'::character varying, 'valid'::character varying, 'invalid'::character varying, 'unknown'::character varying])::text[])))
);


--
-- Name: contact_opportunity_relevance; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.contact_opportunity_relevance (
    id uuid NOT NULL,
    created_at timestamp with time zone NOT NULL,
    organization_id uuid NOT NULL,
    company_opportunity_id uuid NOT NULL,
    contact_id uuid NOT NULL,
    product_id uuid,
    source character varying(8) NOT NULL,
    role character varying(16) NOT NULL,
    function character varying(120),
    reasoning character varying NOT NULL,
    confidence character varying(8),
    needs_review boolean NOT NULL,
    note character varying(500),
    assessment_id uuid,
    profile_hash character varying(64),
    contact_hash character varying(64),
    prompt_version character varying(20),
    model_used character varying(50),
    CONSTRAINT ck_contact_opportunity_relevance_role CHECK (((role)::text = ANY ((ARRAY['decision_maker'::character varying, 'influencer'::character varying, 'user'::character varying, 'not_relevant'::character varying, 'revert'::character varying])::text[]))),
    CONSTRAINT ck_contact_opportunity_relevance_source CHECK (((source)::text = ANY ((ARRAY['model'::character varying, 'human'::character varying])::text[])))
);


--
-- Name: contacts; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.contacts (
    id uuid NOT NULL,
    organization_id uuid NOT NULL,
    company_id uuid NOT NULL,
    full_name character varying(255),
    role_title character varying(255),
    seniority character varying(50),
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    status character varying(30) DEFAULT 'not_contacted'::character varying NOT NULL,
    next_follow_up_at timestamp with time zone,
    next_follow_up_channel character varying(20),
    needs_review boolean DEFAULT false NOT NULL,
    needs_review_reason character varying(255),
    timezone character varying(64),
    source character varying(100),
    confidence double precision,
    CONSTRAINT ck_contacts_next_follow_up_channel CHECK (((next_follow_up_channel)::text = ANY ((ARRAY['email'::character varying, 'linkedin'::character varying])::text[]))),
    CONSTRAINT ck_contacts_status CHECK (((status)::text = ANY ((ARRAY['not_contacted'::character varying, 'contacted'::character varying, 'follow_up_scheduled'::character varying, 'responded'::character varying, 'not_a_fit'::character varying])::text[])))
);


--
-- Name: document_assets; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.document_assets (
    id uuid NOT NULL,
    organization_id uuid NOT NULL,
    document_id uuid NOT NULL,
    version_id uuid NOT NULL,
    locator character varying(80) NOT NULL,
    "position" integer NOT NULL,
    kind character varying(20) NOT NULL,
    status character varying(10) NOT NULL,
    description text,
    note character varying(500),
    width integer,
    height integer,
    provider character varying(30),
    model_used character varying(60),
    prompt_version character varying(20),
    tokens_in integer,
    tokens_out integer,
    est_cost_usd double precision,
    created_at timestamp with time zone NOT NULL,
    CONSTRAINT ck_document_assets_kind CHECK (((kind)::text = ANY ((ARRAY['image'::character varying, 'table'::character varying, 'scanned_page'::character varying])::text[]))),
    CONSTRAINT ck_document_assets_status CHECK (((status)::text = ANY ((ARRAY['described'::character varying, 'skipped'::character varying, 'failed'::character varying])::text[])))
);


--
-- Name: document_audit; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.document_audit (
    id uuid NOT NULL,
    organization_id uuid NOT NULL,
    document_id uuid NOT NULL,
    document_name character varying(255) NOT NULL,
    action character varying(12) NOT NULL,
    detail character varying(500),
    user_id uuid,
    created_at timestamp with time zone NOT NULL,
    CONSTRAINT ck_document_audit_action CHECK (((action)::text = ANY ((ARRAY['uploaded'::character varying, 'new_version'::character varying, 'read_again'::character varying, 'renamed'::character varying, 'deleted'::character varying, 'card_hidden'::character varying, 'card_shown'::character varying, 'summarise'::character varying])::text[])))
);


--
-- Name: document_chunks; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.document_chunks (
    id uuid NOT NULL,
    organization_id uuid NOT NULL,
    document_id uuid NOT NULL,
    version_id uuid NOT NULL,
    ordinal integer NOT NULL,
    locator character varying(80) NOT NULL,
    heading_path character varying(500),
    text text NOT NULL,
    char_count integer NOT NULL,
    embedding public.vector(768),
    embedding_model character varying(60),
    tsv tsvector GENERATED ALWAYS AS (to_tsvector('english'::regconfig, text)) STORED
);


--
-- Name: document_ingestion_events; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.document_ingestion_events (
    id uuid NOT NULL,
    document_id uuid NOT NULL,
    version_id uuid NOT NULL,
    step character varying(20) NOT NULL,
    status character varying(10) NOT NULL,
    message character varying(500) NOT NULL,
    duration_ms integer,
    created_at timestamp with time zone NOT NULL,
    CONSTRAINT ck_document_ingestion_events_status CHECK (((status)::text = ANY ((ARRAY['ok'::character varying, 'warning'::character varying, 'error'::character varying])::text[])))
);


--
-- Name: document_offerings; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.document_offerings (
    document_id uuid NOT NULL,
    product_id uuid NOT NULL
);


--
-- Name: document_pages; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.document_pages (
    id uuid NOT NULL,
    document_id uuid NOT NULL,
    version_id uuid NOT NULL,
    "position" integer NOT NULL,
    locator character varying(80) NOT NULL,
    heading_path character varying(500),
    text text NOT NULL
);


--
-- Name: document_summaries; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.document_summaries (
    id uuid NOT NULL,
    organization_id uuid NOT NULL,
    document_id uuid NOT NULL,
    version_id uuid NOT NULL,
    scope character varying(10) NOT NULL,
    "position" integer NOT NULL,
    locator character varying(80) NOT NULL,
    text text NOT NULL,
    model_used character varying(60),
    prompt_version character varying(20),
    est_cost_usd double precision,
    created_at timestamp with time zone NOT NULL,
    CONSTRAINT ck_document_summaries_scope CHECK (((scope)::text = ANY ((ARRAY['document'::character varying, 'section'::character varying])::text[])))
);


--
-- Name: document_uploads; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.document_uploads (
    id uuid NOT NULL,
    version_id uuid NOT NULL,
    content bytea NOT NULL,
    created_at timestamp with time zone NOT NULL
);


--
-- Name: document_versions; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.document_versions (
    id uuid NOT NULL,
    organization_id uuid NOT NULL,
    document_id uuid NOT NULL,
    version integer NOT NULL,
    original_filename character varying(255) NOT NULL,
    media_type character varying(10) NOT NULL,
    content_hash character varying(64) NOT NULL,
    size_bytes bigint NOT NULL,
    status character varying(12) NOT NULL,
    error character varying(500),
    page_count integer,
    chunk_count integer DEFAULT 0 NOT NULL,
    is_current boolean DEFAULT false NOT NULL,
    processed_at timestamp with time zone,
    created_at timestamp with time zone NOT NULL,
    CONSTRAINT ck_document_versions_media_type CHECK (((media_type)::text = ANY ((ARRAY['pdf'::character varying, 'pptx'::character varying, 'docx'::character varying, 'md'::character varying, 'txt'::character varying])::text[]))),
    CONSTRAINT ck_document_versions_status CHECK (((status)::text = ANY ((ARRAY['queued'::character varying, 'processing'::character varying, 'ready'::character varying, 'failed'::character varying])::text[])))
);


--
-- Name: documents; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.documents (
    id uuid NOT NULL,
    organization_id uuid NOT NULL,
    name character varying(255) NOT NULL,
    uploaded_by uuid,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL
);


--
-- Name: drafts; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.drafts (
    id uuid NOT NULL,
    organization_id uuid NOT NULL,
    company_id uuid NOT NULL,
    contact_id uuid NOT NULL,
    product_id uuid NOT NULL,
    recommendation_id uuid,
    draft_type character varying(20) NOT NULL,
    channel character varying(20) NOT NULL,
    subject character varying(255),
    body character varying NOT NULL,
    status character varying(20) NOT NULL,
    model_used character varying(50) NOT NULL,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    company_opportunity_id uuid,
    prompt_version character varying(20),
    grounding_flags jsonb,
    instruction character varying(600),
    revisions jsonb,
    CONSTRAINT ck_drafts_channel CHECK (((channel)::text = 'email'::text)),
    CONSTRAINT ck_drafts_draft_type CHECK (((draft_type)::text = ANY ((ARRAY['first_touch'::character varying, 'follow_up'::character varying, 'follow_up_2'::character varying, 'follow_up_3'::character varying])::text[]))),
    CONSTRAINT ck_drafts_status CHECK (((status)::text = ANY ((ARRAY['draft'::character varying, 'sent'::character varying, 'discarded'::character varying])::text[])))
);


--
-- Name: enrichment_records; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.enrichment_records (
    id uuid NOT NULL,
    organization_id uuid NOT NULL,
    entity_type character varying(20) NOT NULL,
    entity_id uuid NOT NULL,
    source character varying(100) NOT NULL,
    raw_payload jsonb NOT NULL,
    fetched_at timestamp with time zone NOT NULL,
    created_at timestamp with time zone NOT NULL,
    company_opportunity_id uuid,
    CONSTRAINT ck_enrichment_records_entity_type CHECK (((entity_type)::text = ANY ((ARRAY['company'::character varying, 'contact'::character varying])::text[])))
);


--
-- Name: ingestion_run_companies; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.ingestion_run_companies (
    id uuid NOT NULL,
    created_at timestamp with time zone NOT NULL,
    organization_id uuid NOT NULL,
    run_id uuid NOT NULL,
    company_id uuid NOT NULL,
    relation character varying(10) NOT NULL
);


--
-- Name: ingestion_runs; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.ingestion_runs (
    id uuid NOT NULL,
    organization_id uuid NOT NULL,
    source_type character varying(30) NOT NULL,
    status character varying(30) DEFAULT 'pending'::character varying NOT NULL,
    created_by_user_id uuid,
    summary jsonb,
    error character varying,
    created_at timestamp with time zone NOT NULL,
    raw_input character varying,
    parsed_fields jsonb,
    confirmed_at timestamp with time zone,
    context jsonb,
    CONSTRAINT ck_ingestion_runs_source_type CHECK (((source_type)::text = ANY ((ARRAY['csv'::character varying, 'market_discovery'::character varying])::text[]))),
    CONSTRAINT ck_ingestion_runs_status CHECK (((status)::text = ANY ((ARRAY['pending'::character varying, 'running'::character varying, 'done'::character varying, 'failed'::character varying, 'awaiting_confirmation'::character varying])::text[])))
);


--
-- Name: jobs; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.jobs (
    id uuid NOT NULL,
    organization_id uuid NOT NULL,
    job_type character varying(50) NOT NULL,
    status character varying(20) DEFAULT 'pending'::character varying NOT NULL,
    payload jsonb,
    result jsonb,
    error character varying,
    started_at timestamp with time zone,
    finished_at timestamp with time zone,
    created_at timestamp with time zone NOT NULL,
    progress jsonb,
    ingestion_run_id uuid,
    created_by uuid,
    CONSTRAINT ck_jobs_status CHECK (((status)::text = ANY ((ARRAY['pending'::character varying, 'running'::character varying, 'done'::character varying, 'failed'::character varying])::text[])))
);


--
-- Name: knowledge_cards; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.knowledge_cards (
    id uuid NOT NULL,
    organization_id uuid NOT NULL,
    document_id uuid NOT NULL,
    version_id uuid NOT NULL,
    chunk_id uuid NOT NULL,
    "position" integer NOT NULL,
    kind character varying(20) NOT NULL,
    statement character varying(600) NOT NULL,
    quote text NOT NULL,
    client character varying(255),
    industry character varying(120),
    product_id uuid,
    confidence character varying(10) NOT NULL,
    hidden boolean DEFAULT false NOT NULL,
    model_used character varying(60),
    prompt_version character varying(20),
    embedding public.vector(768),
    embedding_model character varying(60),
    tsv tsvector GENERATED ALWAYS AS (to_tsvector('english'::regconfig, (((((statement)::text || ' '::text) || (COALESCE(client, ''::character varying))::text) || ' '::text) || (COALESCE(industry, ''::character varying))::text))) STORED,
    created_at timestamp with time zone NOT NULL,
    CONSTRAINT ck_knowledge_cards_confidence CHECK (((confidence)::text = ANY ((ARRAY['high'::character varying, 'medium'::character varying, 'low'::character varying])::text[]))),
    CONSTRAINT ck_knowledge_cards_kind CHECK (((kind)::text = ANY ((ARRAY['case_study'::character varying, 'capability'::character varying, 'result'::character varying, 'client'::character varying, 'certification'::character varying, 'partnership'::character varying])::text[])))
);


--
-- Name: offering_pages; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.offering_pages (
    id uuid NOT NULL,
    organization_id uuid NOT NULL,
    url character varying(512) NOT NULL,
    lane character varying(10) NOT NULL,
    title character varying(512),
    lastmod timestamp with time zone,
    content_hash character varying(64),
    verdict character varying(20) NOT NULL,
    reason character varying(255),
    last_fetched_at timestamp with time zone,
    last_checked_at timestamp with time zone,
    force_extract boolean DEFAULT false NOT NULL,
    extra jsonb,
    created_at timestamp with time zone NOT NULL,
    CONSTRAINT ck_offering_pages_lane CHECK (((lane)::text = ANY ((ARRAY['site'::character varying, 'extra'::character varying, 'post'::character varying, 'menu'::character varying])::text[]))),
    CONSTRAINT ck_offering_pages_verdict CHECK (((verdict)::text = ANY ((ARRAY['offering'::character varying, 'not_offering'::character varying, 'failed'::character varying])::text[])))
);


--
-- Name: offering_proposals; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.offering_proposals (
    id uuid NOT NULL,
    organization_id uuid NOT NULL,
    product_id uuid,
    change character varying(20) NOT NULL,
    status character varying(20) NOT NULL,
    kind character varying(20) NOT NULL,
    name character varying(255) NOT NULL,
    description character varying,
    source_url character varying(512) NOT NULL,
    content_hash character varying(64),
    detected_at timestamp with time zone NOT NULL,
    decided_at timestamp with time zone,
    created_at timestamp with time zone NOT NULL,
    origin character varying(10) DEFAULT 'site'::character varying NOT NULL,
    source_excerpt character varying,
    grounding_flags jsonb,
    model_used character varying(50),
    prompt_version character varying(20),
    document_id uuid,
    CONSTRAINT ck_offering_proposals_kind CHECK (((kind)::text = ANY ((ARRAY['service'::character varying, 'product'::character varying])::text[]))),
    CONSTRAINT ck_offering_proposals_status CHECK (((status)::text = ANY ((ARRAY['pending'::character varying, 'approved'::character varying, 'rejected'::character varying, 'withdrawn'::character varying])::text[])))
);


--
-- Name: opportunity_assessments; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.opportunity_assessments (
    id uuid NOT NULL,
    created_at timestamp with time zone NOT NULL,
    organization_id uuid NOT NULL,
    company_opportunity_id uuid NOT NULL,
    version integer NOT NULL,
    verdict character varying(24) NOT NULL,
    summary character varying NOT NULL,
    findings jsonb NOT NULL,
    not_found jsonb NOT NULL,
    dropped_count integer NOT NULL,
    evidence_count integer NOT NULL,
    evidence_set_hash character varying(64) NOT NULL,
    prompt_version character varying(20) NOT NULL,
    model_used character varying(50) NOT NULL,
    CONSTRAINT ck_opportunity_assessments_verdict CHECK (((verdict)::text = ANY ((ARRAY['supported'::character varying, 'emerging'::character varying, 'weak'::character varying, 'insufficient_evidence'::character varying])::text[])))
);


--
-- Name: opportunity_offering_matches; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.opportunity_offering_matches (
    id uuid NOT NULL,
    created_at timestamp with time zone NOT NULL,
    organization_id uuid NOT NULL,
    company_opportunity_id uuid NOT NULL,
    product_id uuid NOT NULL,
    assessment_id uuid,
    band character varying(24) NOT NULL,
    score integer NOT NULL,
    factors jsonb NOT NULL,
    reasoning character varying NOT NULL,
    evidence jsonb NOT NULL,
    needs_review boolean NOT NULL,
    profile_hash character varying(64),
    evidence_set_hash character varying(64) NOT NULL,
    prompt_version character varying(20) NOT NULL,
    model_used character varying(50) NOT NULL,
    knowledge_refs jsonb,
    knowledge_hash character varying(64),
    CONSTRAINT ck_opportunity_offering_matches_band CHECK (((band)::text = ANY ((ARRAY['strong'::character varying, 'potential'::character varying, 'weak'::character varying, 'insufficient_evidence'::character varying])::text[])))
);


--
-- Name: organizations; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.organizations (
    id uuid NOT NULL,
    name character varying(255) NOT NULL,
    created_at timestamp with time zone NOT NULL
);


--
-- Name: outreach_activities; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.outreach_activities (
    id uuid NOT NULL,
    organization_id uuid NOT NULL,
    contact_id uuid NOT NULL,
    channel character varying(20) NOT NULL,
    activity_type character varying(30) NOT NULL,
    template_variant character varying(100),
    notes character varying(500),
    occurred_at timestamp with time zone NOT NULL,
    created_at timestamp with time zone NOT NULL,
    draft_id uuid,
    outcome character varying(30),
    CONSTRAINT ck_outreach_activities_activity_type CHECK (((activity_type)::text = ANY ((ARRAY['sent'::character varying, 'response_received'::character varying])::text[]))),
    CONSTRAINT ck_outreach_activities_channel CHECK (((channel)::text = ANY ((ARRAY['email'::character varying, 'linkedin'::character varying])::text[]))),
    CONSTRAINT ck_outreach_activities_outcome CHECK (((outcome)::text = ANY ((ARRAY['interested'::character varying, 'not_now'::character varying, 'not_interested'::character varying, 'referred'::character varying, 'out_of_office'::character varying])::text[])))
);


--
-- Name: products; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.products (
    id uuid NOT NULL,
    organization_id uuid NOT NULL,
    name character varying(255) NOT NULL,
    description character varying,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    kind character varying(20) DEFAULT 'product'::character varying NOT NULL,
    source character varying(20) DEFAULT 'manual'::character varying NOT NULL,
    source_url character varying(512),
    source_hash character varying(64),
    status character varying(20) DEFAULT 'active'::character varying NOT NULL,
    last_seen_at timestamp with time zone,
    buyer_profile jsonb,
    profile_status character varying(10),
    profile_hash character varying(64),
    profile_source_hash character varying(64),
    CONSTRAINT ck_products_kind CHECK (((kind)::text = ANY ((ARRAY['service'::character varying, 'product'::character varying])::text[]))),
    CONSTRAINT ck_products_profile_status CHECK (((profile_status)::text = ANY ((ARRAY['generated'::character varying, 'edited'::character varying])::text[]))),
    CONSTRAINT ck_products_source CHECK (((source)::text = ANY ((ARRAY['manual'::character varying, 'website'::character varying])::text[]))),
    CONSTRAINT ck_products_status CHECK (((status)::text = ANY ((ARRAY['active'::character varying, 'archived'::character varying])::text[])))
);


--
-- Name: qualification_criteria; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.qualification_criteria (
    id uuid NOT NULL,
    organization_id uuid NOT NULL,
    name character varying(255) NOT NULL,
    description character varying,
    is_disqualifying boolean NOT NULL,
    is_active boolean NOT NULL,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL
);


--
-- Name: qualification_criterion_results; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.qualification_criterion_results (
    id uuid NOT NULL,
    organization_id uuid NOT NULL,
    qualification_result_id uuid NOT NULL,
    "position" smallint NOT NULL,
    criterion_id uuid NOT NULL,
    criterion_name character varying(255) NOT NULL,
    is_disqualifying boolean NOT NULL,
    scope character varying(10) NOT NULL,
    verdict character varying(30) NOT NULL,
    status character varying(10) NOT NULL,
    reasoning text,
    evidence_ref character varying(100),
    evidence_quote text,
    confidence double precision,
    source character varying(100),
    url text,
    created_at timestamp with time zone NOT NULL,
    CONSTRAINT ck_qualification_criterion_results_confidence CHECK (((confidence IS NULL) OR ((confidence >= (0)::double precision) AND (confidence <= (1)::double precision)))),
    CONSTRAINT ck_qualification_criterion_results_scope CHECK (((scope)::text = ANY ((ARRAY['org'::character varying, 'run'::character varying])::text[]))),
    CONSTRAINT ck_qualification_criterion_results_status CHECK (((status)::text = ANY ((ARRAY['PASS'::character varying, 'FAIL'::character varying, 'UNKNOWN'::character varying])::text[]))),
    CONSTRAINT ck_qualification_criterion_results_verdict CHECK (((verdict)::text = ANY ((ARRAY['met'::character varying, 'not_met'::character varying, 'could_not_determine'::character varying])::text[])))
);


--
-- Name: qualification_results; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.qualification_results (
    id uuid NOT NULL,
    organization_id uuid NOT NULL,
    company_id uuid NOT NULL,
    overall_verdict character varying(30) NOT NULL,
    criteria_results jsonb NOT NULL,
    model_used character varying(50) NOT NULL,
    created_at timestamp with time zone NOT NULL,
    priority_score double precision,
    score_breakdown jsonb,
    focus character varying(200),
    prompt_version character varying(20),
    CONSTRAINT ck_qualification_results_overall_verdict CHECK (((overall_verdict)::text = ANY ((ARRAY['qualified'::character varying, 'not_qualified'::character varying, 'could_not_determine'::character varying, 'not_checked'::character varying])::text[])))
);


--
-- Name: quick_check_history; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.quick_check_history (
    id uuid NOT NULL,
    organization_id uuid NOT NULL,
    user_id uuid,
    snapshot_id uuid NOT NULL,
    domain character varying(255) NOT NULL,
    name character varying(255) NOT NULL,
    asked character varying(255),
    focus character varying(200),
    criteria jsonb NOT NULL,
    call character varying(20) NOT NULL,
    summary jsonb NOT NULL,
    sources jsonb NOT NULL,
    cached boolean NOT NULL,
    refreshed boolean NOT NULL,
    model_used character varying(50),
    prompt_version character varying(20),
    created_at timestamp with time zone NOT NULL
);


--
-- Name: recommendations; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.recommendations (
    id uuid NOT NULL,
    organization_id uuid NOT NULL,
    company_id uuid NOT NULL,
    contact_id uuid,
    product_id uuid NOT NULL,
    pitch_summary character varying NOT NULL,
    why_this_company character varying NOT NULL,
    talking_points jsonb NOT NULL,
    model_used character varying(50) NOT NULL,
    created_at timestamp with time zone NOT NULL,
    company_opportunity_id uuid,
    opportunity_assessment_id uuid,
    prompt_version character varying(20),
    knowledge_refs jsonb
);


--
-- Name: review_decisions; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.review_decisions (
    id uuid NOT NULL,
    created_at timestamp with time zone NOT NULL,
    organization_id uuid NOT NULL,
    subject_type character varying(20) NOT NULL,
    subject_id uuid NOT NULL,
    company_id uuid,
    decision character varying(20) NOT NULL,
    was_flagged boolean NOT NULL,
    flag_reason character varying(255),
    snapshot jsonb,
    reason_code character varying(30),
    note character varying(500),
    user_id uuid,
    CONSTRAINT ck_review_decisions_decision CHECK (((decision)::text = ANY ((ARRAY['confirmed'::character varying, 'deleted'::character varying, 'not_a_fit'::character varying, 'restored'::character varying])::text[]))),
    CONSTRAINT ck_review_decisions_reason_code CHECK (((reason_code)::text = ANY ((ARRAY['wrong_industry'::character varying, 'wrong_size'::character varying, 'wrong_location'::character varying, 'not_a_real_company'::character varying, 'already_a_customer'::character varying, 'other'::character varying])::text[]))),
    CONSTRAINT ck_review_decisions_subject_type CHECK (((subject_type)::text = ANY ((ARRAY['company'::character varying, 'contact'::character varying])::text[])))
);


--
-- Name: role_categories; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.role_categories (
    id uuid NOT NULL,
    organization_id uuid NOT NULL,
    name character varying(255) NOT NULL,
    description character varying,
    is_primary_target boolean NOT NULL,
    is_active boolean NOT NULL,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    framing_style character varying(20) NOT NULL
);


--
-- Name: role_relevance_results; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.role_relevance_results (
    id uuid NOT NULL,
    organization_id uuid NOT NULL,
    company_id uuid NOT NULL,
    contact_id uuid NOT NULL,
    matched_category_id uuid,
    matched_category_name character varying(255),
    is_primary_target boolean NOT NULL,
    priority character varying(20) NOT NULL,
    reasoning character varying NOT NULL,
    model_used character varying(50) NOT NULL,
    created_at timestamp with time zone NOT NULL,
    matched_category_framing_style character varying(20),
    prompt_version character varying(20),
    CONSTRAINT ck_role_relevance_results_priority CHECK (((priority)::text = ANY ((ARRAY['primary'::character varying, 'secondary'::character varying, 'not_relevant'::character varying])::text[])))
);


--
-- Name: seed_packs; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.seed_packs (
    name character varying(60) NOT NULL,
    version integer NOT NULL,
    applied_at timestamp with time zone NOT NULL,
    rows_added integer NOT NULL
);


--
-- Name: service_heartbeats; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.service_heartbeats (
    name character varying(50) NOT NULL,
    last_seen_at timestamp with time zone NOT NULL,
    started_at timestamp with time zone NOT NULL,
    pid integer,
    details jsonb
);


--
-- Name: users; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.users (
    id uuid NOT NULL,
    organization_id uuid NOT NULL,
    email character varying(255) NOT NULL,
    role character varying(20) DEFAULT 'rep'::character varying NOT NULL,
    created_at timestamp with time zone NOT NULL,
    firebase_uid character varying(128),
    display_name character varying(255),
    status character varying(20) DEFAULT 'active'::character varying NOT NULL,
    last_sign_in_at timestamp with time zone,
    updated_at timestamp with time zone NOT NULL,
    invited_by uuid,
    CONSTRAINT ck_users_role CHECK (((role)::text = ANY ((ARRAY['admin'::character varying, 'manager'::character varying, 'rep'::character varying])::text[]))),
    CONSTRAINT ck_users_status CHECK (((status)::text = ANY ((ARRAY['active'::character varying, 'disabled'::character varying])::text[])))
);


--
-- Name: alembic_version alembic_version_pkc; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.alembic_version
    ADD CONSTRAINT alembic_version_pkc PRIMARY KEY (version_num);


--
-- Name: access_requests pk_access_requests; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.access_requests
    ADD CONSTRAINT pk_access_requests PRIMARY KEY (id);


--
-- Name: activity_log pk_activity_log; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.activity_log
    ADD CONSTRAINT pk_activity_log PRIMARY KEY (id);


--
-- Name: api_usage pk_api_usage; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.api_usage
    ADD CONSTRAINT pk_api_usage PRIMARY KEY (id);


--
-- Name: companies pk_companies; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.companies
    ADD CONSTRAINT pk_companies PRIMARY KEY (id);


--
-- Name: company_opportunities pk_company_opportunities; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.company_opportunities
    ADD CONSTRAINT pk_company_opportunities PRIMARY KEY (id);


--
-- Name: company_snapshots pk_company_snapshots; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.company_snapshots
    ADD CONSTRAINT pk_company_snapshots PRIMARY KEY (id);


--
-- Name: contact_channels pk_contact_channels; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.contact_channels
    ADD CONSTRAINT pk_contact_channels PRIMARY KEY (id);


--
-- Name: contact_opportunity_relevance pk_contact_opportunity_relevance; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.contact_opportunity_relevance
    ADD CONSTRAINT pk_contact_opportunity_relevance PRIMARY KEY (id);


--
-- Name: contacts pk_contacts; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.contacts
    ADD CONSTRAINT pk_contacts PRIMARY KEY (id);


--
-- Name: document_assets pk_document_assets; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.document_assets
    ADD CONSTRAINT pk_document_assets PRIMARY KEY (id);


--
-- Name: document_audit pk_document_audit; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.document_audit
    ADD CONSTRAINT pk_document_audit PRIMARY KEY (id);


--
-- Name: document_chunks pk_document_chunks; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.document_chunks
    ADD CONSTRAINT pk_document_chunks PRIMARY KEY (id);


--
-- Name: document_ingestion_events pk_document_ingestion_events; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.document_ingestion_events
    ADD CONSTRAINT pk_document_ingestion_events PRIMARY KEY (id);


--
-- Name: document_offerings pk_document_offerings; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.document_offerings
    ADD CONSTRAINT pk_document_offerings PRIMARY KEY (document_id, product_id);


--
-- Name: document_pages pk_document_pages; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.document_pages
    ADD CONSTRAINT pk_document_pages PRIMARY KEY (id);


--
-- Name: document_summaries pk_document_summaries; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.document_summaries
    ADD CONSTRAINT pk_document_summaries PRIMARY KEY (id);


--
-- Name: document_uploads pk_document_uploads; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.document_uploads
    ADD CONSTRAINT pk_document_uploads PRIMARY KEY (id);


--
-- Name: document_versions pk_document_versions; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.document_versions
    ADD CONSTRAINT pk_document_versions PRIMARY KEY (id);


--
-- Name: documents pk_documents; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.documents
    ADD CONSTRAINT pk_documents PRIMARY KEY (id);


--
-- Name: drafts pk_drafts; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.drafts
    ADD CONSTRAINT pk_drafts PRIMARY KEY (id);


--
-- Name: enrichment_records pk_enrichment_records; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.enrichment_records
    ADD CONSTRAINT pk_enrichment_records PRIMARY KEY (id);


--
-- Name: ingestion_run_companies pk_ingestion_run_companies; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ingestion_run_companies
    ADD CONSTRAINT pk_ingestion_run_companies PRIMARY KEY (id);


--
-- Name: ingestion_runs pk_ingestion_runs; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ingestion_runs
    ADD CONSTRAINT pk_ingestion_runs PRIMARY KEY (id);


--
-- Name: jobs pk_jobs; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.jobs
    ADD CONSTRAINT pk_jobs PRIMARY KEY (id);


--
-- Name: knowledge_cards pk_knowledge_cards; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.knowledge_cards
    ADD CONSTRAINT pk_knowledge_cards PRIMARY KEY (id);


--
-- Name: offering_pages pk_offering_pages; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.offering_pages
    ADD CONSTRAINT pk_offering_pages PRIMARY KEY (id);


--
-- Name: offering_proposals pk_offering_proposals; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.offering_proposals
    ADD CONSTRAINT pk_offering_proposals PRIMARY KEY (id);


--
-- Name: opportunity_assessments pk_opportunity_assessments; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.opportunity_assessments
    ADD CONSTRAINT pk_opportunity_assessments PRIMARY KEY (id);


--
-- Name: opportunity_offering_matches pk_opportunity_offering_matches; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.opportunity_offering_matches
    ADD CONSTRAINT pk_opportunity_offering_matches PRIMARY KEY (id);


--
-- Name: organizations pk_organizations; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.organizations
    ADD CONSTRAINT pk_organizations PRIMARY KEY (id);


--
-- Name: outreach_activities pk_outreach_activities; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.outreach_activities
    ADD CONSTRAINT pk_outreach_activities PRIMARY KEY (id);


--
-- Name: products pk_products; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.products
    ADD CONSTRAINT pk_products PRIMARY KEY (id);


--
-- Name: qualification_criteria pk_qualification_criteria; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.qualification_criteria
    ADD CONSTRAINT pk_qualification_criteria PRIMARY KEY (id);


--
-- Name: qualification_criterion_results pk_qualification_criterion_results; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.qualification_criterion_results
    ADD CONSTRAINT pk_qualification_criterion_results PRIMARY KEY (id);


--
-- Name: qualification_results pk_qualification_results; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.qualification_results
    ADD CONSTRAINT pk_qualification_results PRIMARY KEY (id);


--
-- Name: quick_check_history pk_quick_check_history; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.quick_check_history
    ADD CONSTRAINT pk_quick_check_history PRIMARY KEY (id);


--
-- Name: recommendations pk_recommendations; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.recommendations
    ADD CONSTRAINT pk_recommendations PRIMARY KEY (id);


--
-- Name: review_decisions pk_review_decisions; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.review_decisions
    ADD CONSTRAINT pk_review_decisions PRIMARY KEY (id);


--
-- Name: role_categories pk_role_categories; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.role_categories
    ADD CONSTRAINT pk_role_categories PRIMARY KEY (id);


--
-- Name: role_relevance_results pk_role_relevance_results; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.role_relevance_results
    ADD CONSTRAINT pk_role_relevance_results PRIMARY KEY (id);


--
-- Name: seed_packs pk_seed_packs; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.seed_packs
    ADD CONSTRAINT pk_seed_packs PRIMARY KEY (name, version);


--
-- Name: service_heartbeats pk_service_heartbeats; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.service_heartbeats
    ADD CONSTRAINT pk_service_heartbeats PRIMARY KEY (name);


--
-- Name: users pk_users; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.users
    ADD CONSTRAINT pk_users PRIMARY KEY (id);


--
-- Name: company_opportunities uq_company_opportunities_area; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.company_opportunities
    ADD CONSTRAINT uq_company_opportunities_area UNIQUE (organization_id, company_id, area_key);


--
-- Name: document_chunks uq_document_chunks_version_id; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.document_chunks
    ADD CONSTRAINT uq_document_chunks_version_id UNIQUE (version_id, ordinal);


--
-- Name: document_pages uq_document_pages_version_id; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.document_pages
    ADD CONSTRAINT uq_document_pages_version_id UNIQUE (version_id, "position");


--
-- Name: document_summaries uq_document_summaries_version_id; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.document_summaries
    ADD CONSTRAINT uq_document_summaries_version_id UNIQUE (version_id, scope, "position");


--
-- Name: document_uploads uq_document_uploads_version_id; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.document_uploads
    ADD CONSTRAINT uq_document_uploads_version_id UNIQUE (version_id);


--
-- Name: document_versions uq_document_versions_document_id; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.document_versions
    ADD CONSTRAINT uq_document_versions_document_id UNIQUE (document_id, version);


--
-- Name: document_versions uq_document_versions_organization_id; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.document_versions
    ADD CONSTRAINT uq_document_versions_organization_id UNIQUE (organization_id, content_hash);


--
-- Name: ingestion_run_companies uq_ingestion_run_companies_run_company; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ingestion_run_companies
    ADD CONSTRAINT uq_ingestion_run_companies_run_company UNIQUE (run_id, company_id);


--
-- Name: knowledge_cards uq_knowledge_cards_version_id; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.knowledge_cards
    ADD CONSTRAINT uq_knowledge_cards_version_id UNIQUE (version_id, "position");


--
-- Name: offering_pages uq_offering_pages_organization_id; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.offering_pages
    ADD CONSTRAINT uq_offering_pages_organization_id UNIQUE (organization_id, url);


--
-- Name: opportunity_assessments uq_opportunity_assessments_version; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.opportunity_assessments
    ADD CONSTRAINT uq_opportunity_assessments_version UNIQUE (company_opportunity_id, version);


--
-- Name: organizations uq_organizations_name; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.organizations
    ADD CONSTRAINT uq_organizations_name UNIQUE (name);


--
-- Name: products uq_products_organization_id_source_url; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.products
    ADD CONSTRAINT uq_products_organization_id_source_url UNIQUE (organization_id, source_url);


--
-- Name: qualification_criterion_results uq_qualification_criterion_results_qualification_result_id; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.qualification_criterion_results
    ADD CONSTRAINT uq_qualification_criterion_results_qualification_result_id UNIQUE (qualification_result_id, "position");


--
-- Name: recommendations uq_recommendations_opportunity_assessment; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.recommendations
    ADD CONSTRAINT uq_recommendations_opportunity_assessment UNIQUE (company_opportunity_id, product_id, opportunity_assessment_id);


--
-- Name: users uq_users_email; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.users
    ADD CONSTRAINT uq_users_email UNIQUE (email);


--
-- Name: users uq_users_firebase_uid; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.users
    ADD CONSTRAINT uq_users_firebase_uid UNIQUE (firebase_uid);


--
-- Name: ix_access_requests_decided_by; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_access_requests_decided_by ON public.access_requests USING btree (decided_by);


--
-- Name: ix_access_requests_email; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_access_requests_email ON public.access_requests USING btree (email);


--
-- Name: ix_access_requests_organization_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_access_requests_organization_id ON public.access_requests USING btree (organization_id);


--
-- Name: ix_access_requests_status; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_access_requests_status ON public.access_requests USING btree (status);


--
-- Name: ix_activity_log_entity_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_activity_log_entity_id ON public.activity_log USING btree (entity_id);


--
-- Name: ix_activity_log_entity_type; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_activity_log_entity_type ON public.activity_log USING btree (entity_type);


--
-- Name: ix_activity_log_organization_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_activity_log_organization_id ON public.activity_log USING btree (organization_id);


--
-- Name: ix_activity_log_user_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_activity_log_user_id ON public.activity_log USING btree (user_id);


--
-- Name: ix_api_usage_company_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_api_usage_company_id ON public.api_usage USING btree (company_id);


--
-- Name: ix_api_usage_job_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_api_usage_job_id ON public.api_usage USING btree (job_id);


--
-- Name: ix_api_usage_organization_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_api_usage_organization_id ON public.api_usage USING btree (organization_id);


--
-- Name: ix_api_usage_provider; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_api_usage_provider ON public.api_usage USING btree (provider);


--
-- Name: ix_api_usage_run_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_api_usage_run_id ON public.api_usage USING btree (run_id);


--
-- Name: ix_api_usage_user_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_api_usage_user_id ON public.api_usage USING btree (user_id);


--
-- Name: ix_companies_organization_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_companies_organization_id ON public.companies USING btree (organization_id);


--
-- Name: ix_companies_source_ingestion_run_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_companies_source_ingestion_run_id ON public.companies USING btree (source_ingestion_run_id);


--
-- Name: ix_company_opportunities_company_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_company_opportunities_company_id ON public.company_opportunities USING btree (company_id);


--
-- Name: ix_company_opportunities_created_by_run_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_company_opportunities_created_by_run_id ON public.company_opportunities USING btree (created_by_run_id);


--
-- Name: ix_company_opportunities_organization_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_company_opportunities_organization_id ON public.company_opportunities USING btree (organization_id);


--
-- Name: ix_company_snapshots_organization_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_company_snapshots_organization_id ON public.company_snapshots USING btree (organization_id);


--
-- Name: ix_contact_channels_contact_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_contact_channels_contact_id ON public.contact_channels USING btree (contact_id);


--
-- Name: ix_contact_opportunity_relevance_assessment_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_contact_opportunity_relevance_assessment_id ON public.contact_opportunity_relevance USING btree (assessment_id);


--
-- Name: ix_contact_opportunity_relevance_company_opportunity_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_contact_opportunity_relevance_company_opportunity_id ON public.contact_opportunity_relevance USING btree (company_opportunity_id);


--
-- Name: ix_contact_opportunity_relevance_contact_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_contact_opportunity_relevance_contact_id ON public.contact_opportunity_relevance USING btree (contact_id);


--
-- Name: ix_contact_opportunity_relevance_organization_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_contact_opportunity_relevance_organization_id ON public.contact_opportunity_relevance USING btree (organization_id);


--
-- Name: ix_contact_opportunity_relevance_product_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_contact_opportunity_relevance_product_id ON public.contact_opportunity_relevance USING btree (product_id);


--
-- Name: ix_contacts_company_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_contacts_company_id ON public.contacts USING btree (company_id);


--
-- Name: ix_contacts_next_follow_up_at; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_contacts_next_follow_up_at ON public.contacts USING btree (next_follow_up_at);


--
-- Name: ix_contacts_organization_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_contacts_organization_id ON public.contacts USING btree (organization_id);


--
-- Name: ix_document_assets_document_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_document_assets_document_id ON public.document_assets USING btree (document_id);


--
-- Name: ix_document_assets_organization_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_document_assets_organization_id ON public.document_assets USING btree (organization_id);


--
-- Name: ix_document_assets_version_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_document_assets_version_id ON public.document_assets USING btree (version_id);


--
-- Name: ix_document_audit_document_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_document_audit_document_id ON public.document_audit USING btree (document_id);


--
-- Name: ix_document_audit_organization_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_document_audit_organization_id ON public.document_audit USING btree (organization_id);


--
-- Name: ix_document_audit_user_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_document_audit_user_id ON public.document_audit USING btree (user_id);


--
-- Name: ix_document_chunks_document_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_document_chunks_document_id ON public.document_chunks USING btree (document_id);


--
-- Name: ix_document_chunks_embedding; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_document_chunks_embedding ON public.document_chunks USING hnsw (embedding public.vector_cosine_ops);


--
-- Name: ix_document_chunks_organization_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_document_chunks_organization_id ON public.document_chunks USING btree (organization_id);


--
-- Name: ix_document_chunks_tsv; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_document_chunks_tsv ON public.document_chunks USING gin (tsv);


--
-- Name: ix_document_chunks_version_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_document_chunks_version_id ON public.document_chunks USING btree (version_id);


--
-- Name: ix_document_ingestion_events_document_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_document_ingestion_events_document_id ON public.document_ingestion_events USING btree (document_id);


--
-- Name: ix_document_ingestion_events_version_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_document_ingestion_events_version_id ON public.document_ingestion_events USING btree (version_id);


--
-- Name: ix_document_offerings_product_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_document_offerings_product_id ON public.document_offerings USING btree (product_id);


--
-- Name: ix_document_pages_document_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_document_pages_document_id ON public.document_pages USING btree (document_id);


--
-- Name: ix_document_pages_version_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_document_pages_version_id ON public.document_pages USING btree (version_id);


--
-- Name: ix_document_summaries_document_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_document_summaries_document_id ON public.document_summaries USING btree (document_id);


--
-- Name: ix_document_summaries_organization_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_document_summaries_organization_id ON public.document_summaries USING btree (organization_id);


--
-- Name: ix_document_summaries_version_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_document_summaries_version_id ON public.document_summaries USING btree (version_id);


--
-- Name: ix_document_versions_document_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_document_versions_document_id ON public.document_versions USING btree (document_id);


--
-- Name: ix_document_versions_organization_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_document_versions_organization_id ON public.document_versions USING btree (organization_id);


--
-- Name: ix_documents_organization_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_documents_organization_id ON public.documents USING btree (organization_id);


--
-- Name: ix_documents_uploaded_by; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_documents_uploaded_by ON public.documents USING btree (uploaded_by);


--
-- Name: ix_drafts_company_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_drafts_company_id ON public.drafts USING btree (company_id);


--
-- Name: ix_drafts_company_opportunity_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_drafts_company_opportunity_id ON public.drafts USING btree (company_opportunity_id);


--
-- Name: ix_drafts_contact_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_drafts_contact_id ON public.drafts USING btree (contact_id);


--
-- Name: ix_drafts_organization_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_drafts_organization_id ON public.drafts USING btree (organization_id);


--
-- Name: ix_drafts_product_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_drafts_product_id ON public.drafts USING btree (product_id);


--
-- Name: ix_drafts_recommendation_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_drafts_recommendation_id ON public.drafts USING btree (recommendation_id);


--
-- Name: ix_enrichment_records_company_opportunity_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_enrichment_records_company_opportunity_id ON public.enrichment_records USING btree (company_opportunity_id);


--
-- Name: ix_enrichment_records_entity_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_enrichment_records_entity_id ON public.enrichment_records USING btree (entity_id);


--
-- Name: ix_enrichment_records_entity_type; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_enrichment_records_entity_type ON public.enrichment_records USING btree (entity_type);


--
-- Name: ix_enrichment_records_organization_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_enrichment_records_organization_id ON public.enrichment_records USING btree (organization_id);


--
-- Name: ix_ingestion_run_companies_company_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ingestion_run_companies_company_id ON public.ingestion_run_companies USING btree (company_id);


--
-- Name: ix_ingestion_run_companies_organization_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ingestion_run_companies_organization_id ON public.ingestion_run_companies USING btree (organization_id);


--
-- Name: ix_ingestion_run_companies_run_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ingestion_run_companies_run_id ON public.ingestion_run_companies USING btree (run_id);


--
-- Name: ix_ingestion_runs_created_by_user_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ingestion_runs_created_by_user_id ON public.ingestion_runs USING btree (created_by_user_id);


--
-- Name: ix_ingestion_runs_organization_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ingestion_runs_organization_id ON public.ingestion_runs USING btree (organization_id);


--
-- Name: ix_jobs_created_by; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_jobs_created_by ON public.jobs USING btree (created_by);


--
-- Name: ix_jobs_ingestion_run_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_jobs_ingestion_run_id ON public.jobs USING btree (ingestion_run_id);


--
-- Name: ix_jobs_job_type; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_jobs_job_type ON public.jobs USING btree (job_type);


--
-- Name: ix_jobs_organization_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_jobs_organization_id ON public.jobs USING btree (organization_id);


--
-- Name: ix_jobs_status; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_jobs_status ON public.jobs USING btree (status);


--
-- Name: ix_knowledge_cards_chunk_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_knowledge_cards_chunk_id ON public.knowledge_cards USING btree (chunk_id);


--
-- Name: ix_knowledge_cards_document_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_knowledge_cards_document_id ON public.knowledge_cards USING btree (document_id);


--
-- Name: ix_knowledge_cards_embedding; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_knowledge_cards_embedding ON public.knowledge_cards USING hnsw (embedding public.vector_cosine_ops);


--
-- Name: ix_knowledge_cards_organization_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_knowledge_cards_organization_id ON public.knowledge_cards USING btree (organization_id);


--
-- Name: ix_knowledge_cards_product_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_knowledge_cards_product_id ON public.knowledge_cards USING btree (product_id);


--
-- Name: ix_knowledge_cards_tsv; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_knowledge_cards_tsv ON public.knowledge_cards USING gin (tsv);


--
-- Name: ix_knowledge_cards_version_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_knowledge_cards_version_id ON public.knowledge_cards USING btree (version_id);


--
-- Name: ix_offering_pages_organization_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_offering_pages_organization_id ON public.offering_pages USING btree (organization_id);


--
-- Name: ix_offering_proposals_document_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_offering_proposals_document_id ON public.offering_proposals USING btree (document_id);


--
-- Name: ix_offering_proposals_organization_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_offering_proposals_organization_id ON public.offering_proposals USING btree (organization_id);


--
-- Name: ix_offering_proposals_product_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_offering_proposals_product_id ON public.offering_proposals USING btree (product_id);


--
-- Name: ix_offering_proposals_status; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_offering_proposals_status ON public.offering_proposals USING btree (status);


--
-- Name: ix_opportunity_assessments_company_opportunity_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_opportunity_assessments_company_opportunity_id ON public.opportunity_assessments USING btree (company_opportunity_id);


--
-- Name: ix_opportunity_assessments_organization_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_opportunity_assessments_organization_id ON public.opportunity_assessments USING btree (organization_id);


--
-- Name: ix_opportunity_offering_matches_assessment_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_opportunity_offering_matches_assessment_id ON public.opportunity_offering_matches USING btree (assessment_id);


--
-- Name: ix_opportunity_offering_matches_company_opportunity_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_opportunity_offering_matches_company_opportunity_id ON public.opportunity_offering_matches USING btree (company_opportunity_id);


--
-- Name: ix_opportunity_offering_matches_organization_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_opportunity_offering_matches_organization_id ON public.opportunity_offering_matches USING btree (organization_id);


--
-- Name: ix_opportunity_offering_matches_product_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_opportunity_offering_matches_product_id ON public.opportunity_offering_matches USING btree (product_id);


--
-- Name: ix_outreach_activities_contact_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_outreach_activities_contact_id ON public.outreach_activities USING btree (contact_id);


--
-- Name: ix_outreach_activities_draft_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_outreach_activities_draft_id ON public.outreach_activities USING btree (draft_id);


--
-- Name: ix_outreach_activities_occurred_at; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_outreach_activities_occurred_at ON public.outreach_activities USING btree (occurred_at);


--
-- Name: ix_outreach_activities_organization_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_outreach_activities_organization_id ON public.outreach_activities USING btree (organization_id);


--
-- Name: ix_products_organization_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_products_organization_id ON public.products USING btree (organization_id);


--
-- Name: ix_qualification_criteria_organization_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_qualification_criteria_organization_id ON public.qualification_criteria USING btree (organization_id);


--
-- Name: ix_qualification_criterion_results_organization_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_qualification_criterion_results_organization_id ON public.qualification_criterion_results USING btree (organization_id);


--
-- Name: ix_qualification_criterion_results_qualification_result_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_qualification_criterion_results_qualification_result_id ON public.qualification_criterion_results USING btree (qualification_result_id);


--
-- Name: ix_qualification_results_company_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_qualification_results_company_id ON public.qualification_results USING btree (company_id);


--
-- Name: ix_qualification_results_organization_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_qualification_results_organization_id ON public.qualification_results USING btree (organization_id);


--
-- Name: ix_quick_check_history_org_domain; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_quick_check_history_org_domain ON public.quick_check_history USING btree (organization_id, domain);


--
-- Name: ix_quick_check_history_org_user_created; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_quick_check_history_org_user_created ON public.quick_check_history USING btree (organization_id, user_id, created_at);


--
-- Name: ix_quick_check_history_snapshot_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_quick_check_history_snapshot_id ON public.quick_check_history USING btree (snapshot_id);


--
-- Name: ix_quick_check_history_user_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_quick_check_history_user_id ON public.quick_check_history USING btree (user_id);


--
-- Name: ix_recommendations_company_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_recommendations_company_id ON public.recommendations USING btree (company_id);


--
-- Name: ix_recommendations_company_opportunity_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_recommendations_company_opportunity_id ON public.recommendations USING btree (company_opportunity_id);


--
-- Name: ix_recommendations_contact_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_recommendations_contact_id ON public.recommendations USING btree (contact_id);


--
-- Name: ix_recommendations_opportunity_assessment_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_recommendations_opportunity_assessment_id ON public.recommendations USING btree (opportunity_assessment_id);


--
-- Name: ix_recommendations_organization_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_recommendations_organization_id ON public.recommendations USING btree (organization_id);


--
-- Name: ix_recommendations_product_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_recommendations_product_id ON public.recommendations USING btree (product_id);


--
-- Name: ix_review_decisions_company_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_review_decisions_company_id ON public.review_decisions USING btree (company_id);


--
-- Name: ix_review_decisions_organization_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_review_decisions_organization_id ON public.review_decisions USING btree (organization_id);


--
-- Name: ix_review_decisions_subject_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_review_decisions_subject_id ON public.review_decisions USING btree (subject_id);


--
-- Name: ix_review_decisions_user_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_review_decisions_user_id ON public.review_decisions USING btree (user_id);


--
-- Name: ix_role_categories_organization_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_role_categories_organization_id ON public.role_categories USING btree (organization_id);


--
-- Name: ix_role_relevance_results_company_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_role_relevance_results_company_id ON public.role_relevance_results USING btree (company_id);


--
-- Name: ix_role_relevance_results_contact_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_role_relevance_results_contact_id ON public.role_relevance_results USING btree (contact_id);


--
-- Name: ix_role_relevance_results_matched_category_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_role_relevance_results_matched_category_id ON public.role_relevance_results USING btree (matched_category_id);


--
-- Name: ix_role_relevance_results_organization_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_role_relevance_results_organization_id ON public.role_relevance_results USING btree (organization_id);


--
-- Name: ix_users_email; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_users_email ON public.users USING btree (email);


--
-- Name: ix_users_invited_by; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_users_invited_by ON public.users USING btree (invited_by);


--
-- Name: ix_users_organization_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_users_organization_id ON public.users USING btree (organization_id);


--
-- Name: uq_companies_org_domain; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_companies_org_domain ON public.companies USING btree (organization_id, domain) WHERE (domain IS NOT NULL);


--
-- Name: uq_document_versions_one_current; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_document_versions_one_current ON public.document_versions USING btree (document_id) WHERE is_current;


--
-- Name: uq_snapshots_org_domain; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_snapshots_org_domain ON public.company_snapshots USING btree (organization_id, domain);


--
-- Name: access_requests fk_access_requests_decided_by_users; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.access_requests
    ADD CONSTRAINT fk_access_requests_decided_by_users FOREIGN KEY (decided_by) REFERENCES public.users(id);


--
-- Name: access_requests fk_access_requests_organization_id_organizations; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.access_requests
    ADD CONSTRAINT fk_access_requests_organization_id_organizations FOREIGN KEY (organization_id) REFERENCES public.organizations(id);


--
-- Name: activity_log fk_activity_log_organization_id_organizations; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.activity_log
    ADD CONSTRAINT fk_activity_log_organization_id_organizations FOREIGN KEY (organization_id) REFERENCES public.organizations(id);


--
-- Name: activity_log fk_activity_log_user_id_users; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.activity_log
    ADD CONSTRAINT fk_activity_log_user_id_users FOREIGN KEY (user_id) REFERENCES public.users(id) ON DELETE SET NULL;


--
-- Name: companies fk_companies_organization_id_organizations; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.companies
    ADD CONSTRAINT fk_companies_organization_id_organizations FOREIGN KEY (organization_id) REFERENCES public.organizations(id);


--
-- Name: companies fk_companies_source_ingestion_run_id_ingestion_runs; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.companies
    ADD CONSTRAINT fk_companies_source_ingestion_run_id_ingestion_runs FOREIGN KEY (source_ingestion_run_id) REFERENCES public.ingestion_runs(id);


--
-- Name: company_opportunities fk_company_opportunities_company_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.company_opportunities
    ADD CONSTRAINT fk_company_opportunities_company_id FOREIGN KEY (company_id) REFERENCES public.companies(id);


--
-- Name: company_opportunities fk_company_opportunities_created_by_run_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.company_opportunities
    ADD CONSTRAINT fk_company_opportunities_created_by_run_id FOREIGN KEY (created_by_run_id) REFERENCES public.ingestion_runs(id);


--
-- Name: company_opportunities fk_company_opportunities_organization_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.company_opportunities
    ADD CONSTRAINT fk_company_opportunities_organization_id FOREIGN KEY (organization_id) REFERENCES public.organizations(id);


--
-- Name: company_snapshots fk_company_snapshots_organization_id_organizations; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.company_snapshots
    ADD CONSTRAINT fk_company_snapshots_organization_id_organizations FOREIGN KEY (organization_id) REFERENCES public.organizations(id);


--
-- Name: contact_channels fk_contact_channels_contact_id_contacts; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.contact_channels
    ADD CONSTRAINT fk_contact_channels_contact_id_contacts FOREIGN KEY (contact_id) REFERENCES public.contacts(id);


--
-- Name: contact_opportunity_relevance fk_contact_opportunity_relevance_assessment_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.contact_opportunity_relevance
    ADD CONSTRAINT fk_contact_opportunity_relevance_assessment_id FOREIGN KEY (assessment_id) REFERENCES public.opportunity_assessments(id);


--
-- Name: contact_opportunity_relevance fk_contact_opportunity_relevance_company_opportunity_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.contact_opportunity_relevance
    ADD CONSTRAINT fk_contact_opportunity_relevance_company_opportunity_id FOREIGN KEY (company_opportunity_id) REFERENCES public.company_opportunities(id);


--
-- Name: contact_opportunity_relevance fk_contact_opportunity_relevance_contact_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.contact_opportunity_relevance
    ADD CONSTRAINT fk_contact_opportunity_relevance_contact_id FOREIGN KEY (contact_id) REFERENCES public.contacts(id);


--
-- Name: contact_opportunity_relevance fk_contact_opportunity_relevance_organization_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.contact_opportunity_relevance
    ADD CONSTRAINT fk_contact_opportunity_relevance_organization_id FOREIGN KEY (organization_id) REFERENCES public.organizations(id);


--
-- Name: contact_opportunity_relevance fk_contact_opportunity_relevance_product_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.contact_opportunity_relevance
    ADD CONSTRAINT fk_contact_opportunity_relevance_product_id FOREIGN KEY (product_id) REFERENCES public.products(id);


--
-- Name: contacts fk_contacts_company_id_companies; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.contacts
    ADD CONSTRAINT fk_contacts_company_id_companies FOREIGN KEY (company_id) REFERENCES public.companies(id);


--
-- Name: contacts fk_contacts_organization_id_organizations; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.contacts
    ADD CONSTRAINT fk_contacts_organization_id_organizations FOREIGN KEY (organization_id) REFERENCES public.organizations(id);


--
-- Name: document_assets fk_document_assets_document_id_documents; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.document_assets
    ADD CONSTRAINT fk_document_assets_document_id_documents FOREIGN KEY (document_id) REFERENCES public.documents(id) ON DELETE CASCADE;


--
-- Name: document_assets fk_document_assets_organization_id_organizations; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.document_assets
    ADD CONSTRAINT fk_document_assets_organization_id_organizations FOREIGN KEY (organization_id) REFERENCES public.organizations(id);


--
-- Name: document_assets fk_document_assets_version_id_document_versions; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.document_assets
    ADD CONSTRAINT fk_document_assets_version_id_document_versions FOREIGN KEY (version_id) REFERENCES public.document_versions(id) ON DELETE CASCADE;


--
-- Name: document_audit fk_document_audit_organization_id_organizations; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.document_audit
    ADD CONSTRAINT fk_document_audit_organization_id_organizations FOREIGN KEY (organization_id) REFERENCES public.organizations(id);


--
-- Name: document_audit fk_document_audit_user_id_users; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.document_audit
    ADD CONSTRAINT fk_document_audit_user_id_users FOREIGN KEY (user_id) REFERENCES public.users(id);


--
-- Name: document_chunks fk_document_chunks_document_id_documents; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.document_chunks
    ADD CONSTRAINT fk_document_chunks_document_id_documents FOREIGN KEY (document_id) REFERENCES public.documents(id) ON DELETE CASCADE;


--
-- Name: document_chunks fk_document_chunks_organization_id_organizations; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.document_chunks
    ADD CONSTRAINT fk_document_chunks_organization_id_organizations FOREIGN KEY (organization_id) REFERENCES public.organizations(id);


--
-- Name: document_chunks fk_document_chunks_version_id_document_versions; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.document_chunks
    ADD CONSTRAINT fk_document_chunks_version_id_document_versions FOREIGN KEY (version_id) REFERENCES public.document_versions(id) ON DELETE CASCADE;


--
-- Name: document_ingestion_events fk_document_ingestion_events_document_id_documents; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.document_ingestion_events
    ADD CONSTRAINT fk_document_ingestion_events_document_id_documents FOREIGN KEY (document_id) REFERENCES public.documents(id) ON DELETE CASCADE;


--
-- Name: document_ingestion_events fk_document_ingestion_events_version_id_document_versions; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.document_ingestion_events
    ADD CONSTRAINT fk_document_ingestion_events_version_id_document_versions FOREIGN KEY (version_id) REFERENCES public.document_versions(id) ON DELETE CASCADE;


--
-- Name: document_offerings fk_document_offerings_document_id_documents; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.document_offerings
    ADD CONSTRAINT fk_document_offerings_document_id_documents FOREIGN KEY (document_id) REFERENCES public.documents(id) ON DELETE CASCADE;


--
-- Name: document_offerings fk_document_offerings_product_id_products; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.document_offerings
    ADD CONSTRAINT fk_document_offerings_product_id_products FOREIGN KEY (product_id) REFERENCES public.products(id) ON DELETE CASCADE;


--
-- Name: document_pages fk_document_pages_document_id_documents; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.document_pages
    ADD CONSTRAINT fk_document_pages_document_id_documents FOREIGN KEY (document_id) REFERENCES public.documents(id) ON DELETE CASCADE;


--
-- Name: document_pages fk_document_pages_version_id_document_versions; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.document_pages
    ADD CONSTRAINT fk_document_pages_version_id_document_versions FOREIGN KEY (version_id) REFERENCES public.document_versions(id) ON DELETE CASCADE;


--
-- Name: document_summaries fk_document_summaries_document_id_documents; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.document_summaries
    ADD CONSTRAINT fk_document_summaries_document_id_documents FOREIGN KEY (document_id) REFERENCES public.documents(id) ON DELETE CASCADE;


--
-- Name: document_summaries fk_document_summaries_organization_id_organizations; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.document_summaries
    ADD CONSTRAINT fk_document_summaries_organization_id_organizations FOREIGN KEY (organization_id) REFERENCES public.organizations(id);


--
-- Name: document_summaries fk_document_summaries_version_id_document_versions; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.document_summaries
    ADD CONSTRAINT fk_document_summaries_version_id_document_versions FOREIGN KEY (version_id) REFERENCES public.document_versions(id) ON DELETE CASCADE;


--
-- Name: document_uploads fk_document_uploads_version_id_document_versions; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.document_uploads
    ADD CONSTRAINT fk_document_uploads_version_id_document_versions FOREIGN KEY (version_id) REFERENCES public.document_versions(id) ON DELETE CASCADE;


--
-- Name: document_versions fk_document_versions_document_id_documents; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.document_versions
    ADD CONSTRAINT fk_document_versions_document_id_documents FOREIGN KEY (document_id) REFERENCES public.documents(id) ON DELETE CASCADE;


--
-- Name: document_versions fk_document_versions_organization_id_organizations; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.document_versions
    ADD CONSTRAINT fk_document_versions_organization_id_organizations FOREIGN KEY (organization_id) REFERENCES public.organizations(id);


--
-- Name: documents fk_documents_organization_id_organizations; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.documents
    ADD CONSTRAINT fk_documents_organization_id_organizations FOREIGN KEY (organization_id) REFERENCES public.organizations(id);


--
-- Name: documents fk_documents_uploaded_by_users; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.documents
    ADD CONSTRAINT fk_documents_uploaded_by_users FOREIGN KEY (uploaded_by) REFERENCES public.users(id);


--
-- Name: drafts fk_drafts_company_id_companies; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.drafts
    ADD CONSTRAINT fk_drafts_company_id_companies FOREIGN KEY (company_id) REFERENCES public.companies(id);


--
-- Name: drafts fk_drafts_company_opportunity_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.drafts
    ADD CONSTRAINT fk_drafts_company_opportunity_id FOREIGN KEY (company_opportunity_id) REFERENCES public.company_opportunities(id);


--
-- Name: drafts fk_drafts_contact_id_contacts; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.drafts
    ADD CONSTRAINT fk_drafts_contact_id_contacts FOREIGN KEY (contact_id) REFERENCES public.contacts(id);


--
-- Name: drafts fk_drafts_organization_id_organizations; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.drafts
    ADD CONSTRAINT fk_drafts_organization_id_organizations FOREIGN KEY (organization_id) REFERENCES public.organizations(id);


--
-- Name: drafts fk_drafts_product_id_products; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.drafts
    ADD CONSTRAINT fk_drafts_product_id_products FOREIGN KEY (product_id) REFERENCES public.products(id);


--
-- Name: drafts fk_drafts_recommendation_id_recommendations; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.drafts
    ADD CONSTRAINT fk_drafts_recommendation_id_recommendations FOREIGN KEY (recommendation_id) REFERENCES public.recommendations(id);


--
-- Name: enrichment_records fk_enrichment_records_company_opportunity_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.enrichment_records
    ADD CONSTRAINT fk_enrichment_records_company_opportunity_id FOREIGN KEY (company_opportunity_id) REFERENCES public.company_opportunities(id);


--
-- Name: enrichment_records fk_enrichment_records_organization_id_organizations; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.enrichment_records
    ADD CONSTRAINT fk_enrichment_records_organization_id_organizations FOREIGN KEY (organization_id) REFERENCES public.organizations(id);


--
-- Name: ingestion_run_companies fk_ingestion_run_companies_company_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ingestion_run_companies
    ADD CONSTRAINT fk_ingestion_run_companies_company_id FOREIGN KEY (company_id) REFERENCES public.companies(id);


--
-- Name: ingestion_run_companies fk_ingestion_run_companies_organization_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ingestion_run_companies
    ADD CONSTRAINT fk_ingestion_run_companies_organization_id FOREIGN KEY (organization_id) REFERENCES public.organizations(id);


--
-- Name: ingestion_run_companies fk_ingestion_run_companies_run_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ingestion_run_companies
    ADD CONSTRAINT fk_ingestion_run_companies_run_id FOREIGN KEY (run_id) REFERENCES public.ingestion_runs(id);


--
-- Name: ingestion_runs fk_ingestion_runs_created_by_user_id_users; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ingestion_runs
    ADD CONSTRAINT fk_ingestion_runs_created_by_user_id_users FOREIGN KEY (created_by_user_id) REFERENCES public.users(id);


--
-- Name: ingestion_runs fk_ingestion_runs_organization_id_organizations; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ingestion_runs
    ADD CONSTRAINT fk_ingestion_runs_organization_id_organizations FOREIGN KEY (organization_id) REFERENCES public.organizations(id);


--
-- Name: jobs fk_jobs_created_by_users; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.jobs
    ADD CONSTRAINT fk_jobs_created_by_users FOREIGN KEY (created_by) REFERENCES public.users(id) ON DELETE SET NULL;


--
-- Name: jobs fk_jobs_ingestion_run_id_ingestion_runs; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.jobs
    ADD CONSTRAINT fk_jobs_ingestion_run_id_ingestion_runs FOREIGN KEY (ingestion_run_id) REFERENCES public.ingestion_runs(id) ON DELETE SET NULL;


--
-- Name: jobs fk_jobs_organization_id_organizations; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.jobs
    ADD CONSTRAINT fk_jobs_organization_id_organizations FOREIGN KEY (organization_id) REFERENCES public.organizations(id);


--
-- Name: knowledge_cards fk_knowledge_cards_chunk_id_document_chunks; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.knowledge_cards
    ADD CONSTRAINT fk_knowledge_cards_chunk_id_document_chunks FOREIGN KEY (chunk_id) REFERENCES public.document_chunks(id) ON DELETE CASCADE;


--
-- Name: knowledge_cards fk_knowledge_cards_document_id_documents; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.knowledge_cards
    ADD CONSTRAINT fk_knowledge_cards_document_id_documents FOREIGN KEY (document_id) REFERENCES public.documents(id) ON DELETE CASCADE;


--
-- Name: knowledge_cards fk_knowledge_cards_organization_id_organizations; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.knowledge_cards
    ADD CONSTRAINT fk_knowledge_cards_organization_id_organizations FOREIGN KEY (organization_id) REFERENCES public.organizations(id);


--
-- Name: knowledge_cards fk_knowledge_cards_product_id_products; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.knowledge_cards
    ADD CONSTRAINT fk_knowledge_cards_product_id_products FOREIGN KEY (product_id) REFERENCES public.products(id) ON DELETE SET NULL;


--
-- Name: knowledge_cards fk_knowledge_cards_version_id_document_versions; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.knowledge_cards
    ADD CONSTRAINT fk_knowledge_cards_version_id_document_versions FOREIGN KEY (version_id) REFERENCES public.document_versions(id) ON DELETE CASCADE;


--
-- Name: offering_pages fk_offering_pages_organization_id_organizations; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.offering_pages
    ADD CONSTRAINT fk_offering_pages_organization_id_organizations FOREIGN KEY (organization_id) REFERENCES public.organizations(id);


--
-- Name: offering_proposals fk_offering_proposals_document_id_documents; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.offering_proposals
    ADD CONSTRAINT fk_offering_proposals_document_id_documents FOREIGN KEY (document_id) REFERENCES public.documents(id) ON DELETE SET NULL;


--
-- Name: offering_proposals fk_offering_proposals_organization_id_organizations; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.offering_proposals
    ADD CONSTRAINT fk_offering_proposals_organization_id_organizations FOREIGN KEY (organization_id) REFERENCES public.organizations(id);


--
-- Name: offering_proposals fk_offering_proposals_product_id_products; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.offering_proposals
    ADD CONSTRAINT fk_offering_proposals_product_id_products FOREIGN KEY (product_id) REFERENCES public.products(id);


--
-- Name: opportunity_assessments fk_opportunity_assessments_company_opportunity_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.opportunity_assessments
    ADD CONSTRAINT fk_opportunity_assessments_company_opportunity_id FOREIGN KEY (company_opportunity_id) REFERENCES public.company_opportunities(id);


--
-- Name: opportunity_assessments fk_opportunity_assessments_organization_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.opportunity_assessments
    ADD CONSTRAINT fk_opportunity_assessments_organization_id FOREIGN KEY (organization_id) REFERENCES public.organizations(id);


--
-- Name: opportunity_offering_matches fk_opportunity_offering_matches_assessment_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.opportunity_offering_matches
    ADD CONSTRAINT fk_opportunity_offering_matches_assessment_id FOREIGN KEY (assessment_id) REFERENCES public.opportunity_assessments(id);


--
-- Name: opportunity_offering_matches fk_opportunity_offering_matches_company_opportunity_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.opportunity_offering_matches
    ADD CONSTRAINT fk_opportunity_offering_matches_company_opportunity_id FOREIGN KEY (company_opportunity_id) REFERENCES public.company_opportunities(id);


--
-- Name: opportunity_offering_matches fk_opportunity_offering_matches_organization_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.opportunity_offering_matches
    ADD CONSTRAINT fk_opportunity_offering_matches_organization_id FOREIGN KEY (organization_id) REFERENCES public.organizations(id);


--
-- Name: opportunity_offering_matches fk_opportunity_offering_matches_product_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.opportunity_offering_matches
    ADD CONSTRAINT fk_opportunity_offering_matches_product_id FOREIGN KEY (product_id) REFERENCES public.products(id);


--
-- Name: outreach_activities fk_outreach_activities_contact_id_contacts; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.outreach_activities
    ADD CONSTRAINT fk_outreach_activities_contact_id_contacts FOREIGN KEY (contact_id) REFERENCES public.contacts(id);


--
-- Name: outreach_activities fk_outreach_activities_draft_id_drafts; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.outreach_activities
    ADD CONSTRAINT fk_outreach_activities_draft_id_drafts FOREIGN KEY (draft_id) REFERENCES public.drafts(id);


--
-- Name: outreach_activities fk_outreach_activities_organization_id_organizations; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.outreach_activities
    ADD CONSTRAINT fk_outreach_activities_organization_id_organizations FOREIGN KEY (organization_id) REFERENCES public.organizations(id);


--
-- Name: products fk_products_organization_id_organizations; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.products
    ADD CONSTRAINT fk_products_organization_id_organizations FOREIGN KEY (organization_id) REFERENCES public.organizations(id);


--
-- Name: qualification_criterion_results fk_qual_criterion_results_organization; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.qualification_criterion_results
    ADD CONSTRAINT fk_qual_criterion_results_organization FOREIGN KEY (organization_id) REFERENCES public.organizations(id);


--
-- Name: qualification_criterion_results fk_qual_criterion_results_result; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.qualification_criterion_results
    ADD CONSTRAINT fk_qual_criterion_results_result FOREIGN KEY (qualification_result_id) REFERENCES public.qualification_results(id) ON DELETE CASCADE;


--
-- Name: qualification_criteria fk_qualification_criteria_organization_id_organizations; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.qualification_criteria
    ADD CONSTRAINT fk_qualification_criteria_organization_id_organizations FOREIGN KEY (organization_id) REFERENCES public.organizations(id);


--
-- Name: qualification_results fk_qualification_results_company_id_companies; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.qualification_results
    ADD CONSTRAINT fk_qualification_results_company_id_companies FOREIGN KEY (company_id) REFERENCES public.companies(id);


--
-- Name: qualification_results fk_qualification_results_organization_id_organizations; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.qualification_results
    ADD CONSTRAINT fk_qualification_results_organization_id_organizations FOREIGN KEY (organization_id) REFERENCES public.organizations(id);


--
-- Name: quick_check_history fk_quick_check_history_organization_id_organizations; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.quick_check_history
    ADD CONSTRAINT fk_quick_check_history_organization_id_organizations FOREIGN KEY (organization_id) REFERENCES public.organizations(id);


--
-- Name: quick_check_history fk_quick_check_history_snapshot_id_company_snapshots; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.quick_check_history
    ADD CONSTRAINT fk_quick_check_history_snapshot_id_company_snapshots FOREIGN KEY (snapshot_id) REFERENCES public.company_snapshots(id) ON DELETE CASCADE;


--
-- Name: quick_check_history fk_quick_check_history_user_id_users; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.quick_check_history
    ADD CONSTRAINT fk_quick_check_history_user_id_users FOREIGN KEY (user_id) REFERENCES public.users(id) ON DELETE SET NULL;


--
-- Name: recommendations fk_recommendations_company_id_companies; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.recommendations
    ADD CONSTRAINT fk_recommendations_company_id_companies FOREIGN KEY (company_id) REFERENCES public.companies(id);


--
-- Name: recommendations fk_recommendations_company_opportunity_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.recommendations
    ADD CONSTRAINT fk_recommendations_company_opportunity_id FOREIGN KEY (company_opportunity_id) REFERENCES public.company_opportunities(id);


--
-- Name: recommendations fk_recommendations_contact_id_contacts; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.recommendations
    ADD CONSTRAINT fk_recommendations_contact_id_contacts FOREIGN KEY (contact_id) REFERENCES public.contacts(id);


--
-- Name: recommendations fk_recommendations_opportunity_assessment_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.recommendations
    ADD CONSTRAINT fk_recommendations_opportunity_assessment_id FOREIGN KEY (opportunity_assessment_id) REFERENCES public.opportunity_assessments(id);


--
-- Name: recommendations fk_recommendations_organization_id_organizations; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.recommendations
    ADD CONSTRAINT fk_recommendations_organization_id_organizations FOREIGN KEY (organization_id) REFERENCES public.organizations(id);


--
-- Name: recommendations fk_recommendations_product_id_products; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.recommendations
    ADD CONSTRAINT fk_recommendations_product_id_products FOREIGN KEY (product_id) REFERENCES public.products(id);


--
-- Name: review_decisions fk_review_decisions_user_id_users; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.review_decisions
    ADD CONSTRAINT fk_review_decisions_user_id_users FOREIGN KEY (user_id) REFERENCES public.users(id);


--
-- Name: role_categories fk_role_categories_organization_id_organizations; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.role_categories
    ADD CONSTRAINT fk_role_categories_organization_id_organizations FOREIGN KEY (organization_id) REFERENCES public.organizations(id);


--
-- Name: role_relevance_results fk_role_relevance_results_company_id_companies; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.role_relevance_results
    ADD CONSTRAINT fk_role_relevance_results_company_id_companies FOREIGN KEY (company_id) REFERENCES public.companies(id);


--
-- Name: role_relevance_results fk_role_relevance_results_contact_id_contacts; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.role_relevance_results
    ADD CONSTRAINT fk_role_relevance_results_contact_id_contacts FOREIGN KEY (contact_id) REFERENCES public.contacts(id);


--
-- Name: role_relevance_results fk_role_relevance_results_matched_category_id_role_categories; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.role_relevance_results
    ADD CONSTRAINT fk_role_relevance_results_matched_category_id_role_categories FOREIGN KEY (matched_category_id) REFERENCES public.role_categories(id);


--
-- Name: role_relevance_results fk_role_relevance_results_organization_id_organizations; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.role_relevance_results
    ADD CONSTRAINT fk_role_relevance_results_organization_id_organizations FOREIGN KEY (organization_id) REFERENCES public.organizations(id);


--
-- Name: users fk_users_invited_by_users; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.users
    ADD CONSTRAINT fk_users_invited_by_users FOREIGN KEY (invited_by) REFERENCES public.users(id);


--
-- Name: users fk_users_organization_id_organizations; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.users
    ADD CONSTRAINT fk_users_organization_id_organizations FOREIGN KEY (organization_id) REFERENCES public.organizations(id);


--
-- PostgreSQL database dump complete
--



-- The one row the migrations seed: the default organization every record belongs to.
INSERT INTO public.organizations (id, name, created_at)
VALUES ('00000000-0000-0000-0000-000000000001', 'Internal', now());

-- Marks the schema as up to date for the migration tool.
INSERT INTO public.alembic_version (version_num) VALUES ('f1c8a4d6e2b3');

COMMIT;
