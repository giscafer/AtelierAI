import { useCallback, useEffect, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import ReactMarkdown from 'react-markdown';
import { CloudUpload, Film, ImageIcon, Loader2, Sparkles, X } from 'lucide-react';

import AgentArtifactGallery from '@/components/AgentArtifactGallery/index.jsx';
import ModelSelector from '@/components/ModelSelector/index.jsx';
import VideoUpgradeDialog from '@/components/VideoUpgradeDialog/index.jsx';
import WorkflowStreamPanel from '@/components/WorkflowStreamPanel/index.jsx';
import { useAgentStreamContext } from '@/contexts/AgentStreamContext/index.jsx';
import {
  Accordion,
  AccordionContent,
  AccordionItem,
  AccordionTrigger,
} from '@/components/ui/accordion';
import { Alert, AlertDescription } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { RadioGroup, RadioGroupItem } from '@/components/ui/radio-group';
import { Separator } from '@/components/ui/separator';
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select';
import { Textarea } from '@/components/ui/textarea';
import { TextareaField } from '@/components/ui/textarea-field';
import { cn } from '@/lib/utils';
import { lookupPantoneTcx } from '@/lib/pantoneTcx.js';
import { compressImagesForUpload } from '@/lib/compressImage.js';
import {
  getDefaultPatternLayers,
  hasPatternDesignContent,
  PATTERN_LAYER_I18N,
  PATTERN_LAYER_KEYS,
  PATTERN_LAYER_MAX_LENGTH,
} from '@/lib/patternDesignLayers.js';
import { useVideoEntitlement } from '@/hooks/useVideoEntitlement.js';
import {
  getStoredModelKey,
  IMAGE_MODEL_STORAGE_KEY,
  VIDEO_MODEL_STORAGE_KEY,
} from '@/hooks/useMediaModels.js';
import {
  DEFAULT_DISPLAY_SCENE,
  DISPLAY_SCENE_OPTIONS,
  PAGE_MODE_GARMENT,
  PAGE_MODE_GARMENT_CAD,
  PAGE_MODE_PATTERN,
  PAGE_MODE_TRY_ON,
  TRY_ON_CATEGORY_OPTIONS,
} from '@/constants/panoramaWeaver.js';
import {
  isFabricWeaverWorkflow,
  WS_FABRIC_WEAVER_IMAGES_COMPLETE,
  WS_FABRIC_WEAVER_GARMENT_CAD_COMPLETE,
  WS_FABRIC_WEAVER_PATTERN_VARIATIONS_COMPLETE,
  WS_FABRIC_WEAVER_TRY_ON_COMPLETE,
  WS_FABRIC_WEAVER_VIDEO_COMPLETE,
} from '@/constants/workflows.js';

const MAX_GARMENT_REFERENCE_IMAGES = 2;
const MAX_PATTERN_REFERENCE_IMAGES = 1;
const MAX_CAD_REFERENCE_IMAGES = 1;
const DEFAULT_FABRIC_COLOR = '#C4A77D';

function normalizeHexColor(value) {
  const raw = String(value || '').trim();
  if (!raw) return null;
  const withHash = raw.startsWith('#') ? raw : `#${raw}`;
  if (/^#[0-9A-Fa-f]{6}$/.test(withHash)) return withHash.toUpperCase();
  return null;
}

function normalizeStreamLog(event, data) {
  if (event === 'artifact' && data?.content) {
    const { content, ...rest } = data;
    return {
      event,
      data: { ...rest, content_kb: Math.round(String(content).length / 1024) },
    };
  }
  return { event, data };
}

export default function PanoramaWeaverPage() {
  const { t } = useTranslation();
  const { isApiHealthy, runWorkflowJob } = useAgentStreamContext();
  const {
    billingEnabled,
    videoAllowed,
    currentPlan,
    upgradePlan,
    contactEmail,
    upgradeOpen,
    setUpgradeOpen,
    requireVideo,
  } = useVideoEntitlement();
  const fileInputRef = useRef(null);
  const modelFileInputRef = useRef(null);
  const fabricFileInputRef = useRef(null);
  const tryOnInFlightRef = useRef(false);

  const [loadingImages, setLoadingImages] = useState(false);
  const [loadingPatterns, setLoadingPatterns] = useState(false);
  const [loadingCad, setLoadingCad] = useState(false);
  const [loadingTryOn, setLoadingTryOn] = useState(false);
  const [loadingVideo, setLoadingVideo] = useState(false);
  const [pageMode, setPageMode] = useState(PAGE_MODE_GARMENT);
  const [sessionId, setSessionId] = useState(null);
  const [referenceImages, setReferenceImages] = useState([]);
  const [modelImage, setModelImage] = useState(null);
  const [fabricImage, setFabricImage] = useState(null);
  const [garmentConstraints, setGarmentConstraints] = useState('');
  const [includeGrid, setIncludeGrid] = useState(true);
  const [recolorFabric, setRecolorFabric] = useState(false);
  const [fabricColor, setFabricColor] = useState(DEFAULT_FABRIC_COLOR);
  const [hexInput, setHexInput] = useState(DEFAULT_FABRIC_COLOR);
  const [pantoneInput, setPantoneInput] = useState('');
  const [pantoneResolved, setPantoneResolved] = useState(null);
  const [pantoneError, setPantoneError] = useState('');
  const [displayScene, setDisplayScene] = useState(DEFAULT_DISPLAY_SCENE);
  const [patternLayers, setPatternLayers] = useState({
    lock: '',
    replace: '',
    preserve: '',
    prohibitions: '',
  });
  const [analysis, setAnalysis] = useState('');
  const [patternAnalysis, setPatternAnalysis] = useState('');
  const [cadRequirement, setCadRequirement] = useState('');
  const [cadFeedback, setCadFeedback] = useState('');
  const [cadCurrentPrompt, setCadCurrentPrompt] = useState('');
  const [cadAnalysis, setCadAnalysis] = useState('');
  const [cadArtifacts, setCadArtifacts] = useState([]);
  const [cadError, setCadError] = useState('');
  const [tryOnFromFabric, setTryOnFromFabric] = useState(false);
  const [tryOnGarmentDescription, setTryOnGarmentDescription] = useState('');
  const [tryOnCategory, setTryOnCategory] = useState('upper_body');
  const [tryOnGarmentArtifacts, setTryOnGarmentArtifacts] = useState([]);
  const [imageArtifacts, setImageArtifacts] = useState([]);
  const [patternArtifacts, setPatternArtifacts] = useState([]);
  const [tryOnArtifacts, setTryOnArtifacts] = useState([]);
  const [videoArtifacts, setVideoArtifacts] = useState([]);
  const [selectedImage, setSelectedImage] = useState('1');
  const [sceneDescription, setSceneDescription] = useState('');
  const [imageError, setImageError] = useState('');
  const [patternError, setPatternError] = useState('');
  const [tryOnError, setTryOnError] = useState('');
  const [videoError, setVideoError] = useState('');
  const [streamLogs, setStreamLogs] = useState([]);
  const [streamPhase, setStreamPhase] = useState('images');
  const [streamPanelOpen, setStreamPanelOpen] = useState(false);
  const [imageModel, setImageModel] = useState(() =>
    getStoredModelKey(IMAGE_MODEL_STORAGE_KEY, 'flux-2-pro'));
  const [videoModel, setVideoModel] = useState(() =>
    getStoredModelKey(VIDEO_MODEL_STORAGE_KEY, 'seedance-2-fast'));

  const appendStreamLog = useCallback((event, data) => {
    setStreamLogs((prev) => [...prev, normalizeStreamLog(event, data)]);
  }, []);

  const hasGarmentImages = imageArtifacts.length > 0;
  const hasPatternImages = patternArtifacts.length > 0;
  const hasCadImages = cadArtifacts.length > 0;
  const hasTryOnImages = tryOnArtifacts.length > 0;
  const hasTryOnGarmentImages = tryOnGarmentArtifacts.length > 0;
  const isUploadBusy = loadingImages || loadingPatterns || loadingCad || loadingTryOn;
  const canGenerateGarments = referenceImages.length > 0 && !isUploadBusy;
  const canGeneratePatterns = referenceImages.length > 0
    && !isUploadBusy
    && (recolorFabric || hasPatternDesignContent(patternLayers));
  const canGenerateCad = cadRequirement.trim().length > 0 && !isUploadBusy;
  const canIterateCad = cadFeedback.trim().length > 0
    && cadCurrentPrompt.trim().length > 0
    && !isUploadBusy;
  const canGenerateTryOn = Boolean(modelImage && fabricImage && !isUploadBusy)
    && (tryOnFromFabric
      ? garmentConstraints.trim().length > 0
      : tryOnGarmentDescription.trim().length > 0 && TRY_ON_CATEGORY_OPTIONS.includes(tryOnCategory));
  const videoSourceArtifacts = pageMode === PAGE_MODE_TRY_ON ? tryOnArtifacts : imageArtifacts;
  const hasVideoSourceImages = videoSourceArtifacts.length > 0;
  const maxReferenceImages = pageMode === PAGE_MODE_PATTERN
    ? MAX_PATTERN_REFERENCE_IMAGES
    : pageMode === PAGE_MODE_GARMENT_CAD
      ? MAX_CAD_REFERENCE_IMAGES
      : MAX_GARMENT_REFERENCE_IMAGES;
  const isSingleReferenceMode = pageMode === PAGE_MODE_PATTERN || pageMode === PAGE_MODE_GARMENT_CAD;

  useEffect(() => {
    if (pageMode !== PAGE_MODE_PATTERN) return;
    setPatternLayers((prev) => (
      hasPatternDesignContent(prev) ? prev : getDefaultPatternLayers(t)
    ));
  }, [pageMode, t]);

  const updatePatternLayer = useCallback((key, value) => {
    setPatternLayers((prev) => ({ ...prev, [key]: value }));
  }, []);

  useEffect(() => {
    if (pageMode !== PAGE_MODE_PATTERN && pageMode !== PAGE_MODE_GARMENT_CAD) return;
    const maxImages = pageMode === PAGE_MODE_PATTERN
      ? MAX_PATTERN_REFERENCE_IMAGES
      : MAX_CAD_REFERENCE_IMAGES;
    setReferenceImages((prev) => {
      if (prev.length <= maxImages) return prev;
      prev.slice(maxImages).forEach(({ previewUrl }) => URL.revokeObjectURL(previewUrl));
      return prev.slice(0, maxImages);
    });
  }, [pageMode]);

  const applyPantoneLookup = useCallback(() => {
    const trimmed = pantoneInput.trim();
    if (!trimmed) {
      setPantoneError('');
      setPantoneResolved(null);
      return true;
    }

    const match = lookupPantoneTcx(trimmed);
    if (!match) {
      setPantoneError(t('panoramaWeaver.pantoneNotFound'));
      setPantoneResolved(null);
      return false;
    }

    setPantoneError('');
    setPantoneResolved(match);
    setFabricColor(match.hex);
    setHexInput(match.hex);
    setPantoneInput(`${match.tcx} TCX`);
    return true;
  }, [pantoneInput, t]);

  const handleHexCommit = useCallback((value) => {
    const normalized = normalizeHexColor(value);
    if (!normalized) {
      setHexInput(fabricColor);
      return;
    }
    setFabricColor(normalized);
    setHexInput(normalized);
    setPantoneInput('');
    setPantoneResolved(null);
    setPantoneError('');
  }, [fabricColor]);

  const handleColorPickerChange = useCallback((value) => {
    const normalized = normalizeHexColor(value);
    if (!normalized) return;
    setFabricColor(normalized);
    setHexInput(normalized);
    setPantoneInput('');
    setPantoneResolved(null);
    setPantoneError('');
  }, []);

  const handleFabricWeaverEvent = useCallback(
    (event, data, phaseHint) => {
      if (!isFabricWeaverWorkflow(data?.workflow) && event !== 'error') return;
      const phase = data?.phase ?? phaseHint;

      if (['log', 'text_response', 'artifact', 'error', 'done'].includes(event)) {
        appendStreamLog(event, data);
      }

      if (event === WS_FABRIC_WEAVER_IMAGES_COMPLETE
        || event === WS_FABRIC_WEAVER_PATTERN_VARIATIONS_COMPLETE
        || event === WS_FABRIC_WEAVER_GARMENT_CAD_COMPLETE
        || event === WS_FABRIC_WEAVER_TRY_ON_COMPLETE
        || event === WS_FABRIC_WEAVER_VIDEO_COMPLETE) {
        appendStreamLog(event, data);
      }

      if (event === 'text_response' && phase === 'images' && data.text) {
        setAnalysis(data.text);
      }

      if (event === 'text_response' && phase === 'pattern_variations' && data.text) {
        setPatternAnalysis(data.text);
      }

      if (event === 'text_response' && phase === 'garment_cad' && data.text) {
        setCadAnalysis(data.text);
        if (data.compiled_prompt) {
          setCadCurrentPrompt(data.compiled_prompt);
        }
      }

      if (event === 'artifact') {
        if (phase === 'images') {
          setImageArtifacts((prev) => [...prev, data]);
        } else if (phase === 'pattern_variations') {
          setPatternArtifacts((prev) => [...prev, data]);
        } else if (phase === 'garment_cad') {
          setCadArtifacts((prev) => [...prev, data]);
        } else if (phase === 'try_on') {
          if (data.section_name === '成衣图') {
            setTryOnGarmentArtifacts((prev) => [...prev, data]);
          } else {
            setTryOnArtifacts((prev) => [...prev, data]);
          }
        } else if (phase === 'video') {
          setVideoArtifacts((prev) => [...prev, data]);
        }
      }

      if (event === WS_FABRIC_WEAVER_IMAGES_COMPLETE) {
        setSessionId(data.session_id);
        setLoadingImages(false);
        setImageError('');
      }

      if (event === WS_FABRIC_WEAVER_PATTERN_VARIATIONS_COMPLETE) {
        setSessionId(data.session_id);
        setLoadingPatterns(false);
        setPatternError('');
      }

      if (event === WS_FABRIC_WEAVER_GARMENT_CAD_COMPLETE) {
        setSessionId(data.session_id);
        setLoadingCad(false);
        setCadError('');
        if (data.compiled_prompt) {
          setCadCurrentPrompt(data.compiled_prompt);
        }
      }

      if (event === WS_FABRIC_WEAVER_TRY_ON_COMPLETE) {
        setSessionId(data.session_id);
        setLoadingTryOn(false);
        setTryOnError('');
      }

      if (event === WS_FABRIC_WEAVER_VIDEO_COMPLETE) {
        setLoadingVideo(false);
        setVideoError('');
      }

      if (event === 'error') {
        const message = typeof data === 'string' ? data : data.message || t('panoramaWeaver.unknownError');
        if (phase === 'video') {
          setVideoError(message);
          setLoadingVideo(false);
        } else if (phase === 'pattern_variations') {
          setPatternError(message);
          setLoadingPatterns(false);
        } else if (phase === 'garment_cad') {
          setCadError(message);
          setLoadingCad(false);
        } else if (phase === 'try_on') {
          setTryOnError(message);
          setLoadingTryOn(false);
        } else {
          setImageError(message);
          setLoadingImages(false);
        }
      }

      if (event === 'done') {
        if (phase === 'video' || phaseHint === 'video') {
          setLoadingVideo(false);
        } else if (phase === 'pattern_variations' || phaseHint === 'pattern_variations') {
          setLoadingPatterns(false);
        } else if (phase === 'garment_cad' || phaseHint === 'garment_cad') {
          setLoadingCad(false);
        } else if (phase === 'try_on' || phaseHint === 'try_on') {
          setLoadingTryOn(false);
        } else {
          setLoadingImages(false);
        }
      }
    },
    [appendStreamLog, t],
  );

  const clearGenerationResults = useCallback(() => {
    setAnalysis('');
    setPatternAnalysis('');
    setCadAnalysis('');
    setCadCurrentPrompt('');
    setImageArtifacts([]);
    setPatternArtifacts([]);
    setCadArtifacts([]);
    setTryOnArtifacts([]);
    setTryOnGarmentArtifacts([]);
    setVideoArtifacts([]);
    setSessionId(null);
    setSelectedImage('1');
  }, []);

  const addReferenceFiles = useCallback(
    (fileList) => {
      const incoming = Array.from(fileList || []).filter((f) => f.type.startsWith('image/'));
      if (incoming.length === 0) {
        setImageError(t('panoramaWeaver.invalidFile'));
        return;
      }

      setImageError('');
      setVideoError('');
      clearGenerationResults();

      setReferenceImages((prev) => {
        if (pageMode === PAGE_MODE_PATTERN || pageMode === PAGE_MODE_GARMENT_CAD) {
          prev.forEach(({ previewUrl }) => URL.revokeObjectURL(previewUrl));
          const file = incoming[0];
          return [{
            id: crypto.randomUUID(),
            file,
            previewUrl: URL.createObjectURL(file),
          }];
        }

        const merged = [...prev];
        for (const file of incoming) {
          if (merged.length >= MAX_GARMENT_REFERENCE_IMAGES) break;
          merged.push({
            id: crypto.randomUUID(),
            file,
            previewUrl: URL.createObjectURL(file),
          });
        }
        return merged;
      });
    },
    [clearGenerationResults, pageMode, t],
  );

  const removeReferenceImage = useCallback((id) => {
    setReferenceImages((prev) => {
      const target = prev.find((item) => item.id === id);
      if (target?.previewUrl) URL.revokeObjectURL(target.previewUrl);
      return prev.filter((item) => item.id !== id);
    });
    clearGenerationResults();
  }, [clearGenerationResults]);

  const setTryOnImageSlot = useCallback((slot, file) => {
    if (!file?.type?.startsWith('image/')) {
      setTryOnError(t('panoramaWeaver.invalidFile'));
      return;
    }
    setTryOnError('');
    setVideoError('');
    clearGenerationResults();
    const next = {
      id: crypto.randomUUID(),
      file,
      previewUrl: URL.createObjectURL(file),
    };
    if (slot === 'model') {
      setModelImage((prev) => {
        if (prev?.previewUrl) URL.revokeObjectURL(prev.previewUrl);
        return next;
      });
    } else {
      setFabricImage((prev) => {
        if (prev?.previewUrl) URL.revokeObjectURL(prev.previewUrl);
        return next;
      });
    }
  }, [clearGenerationResults, t]);

  const removeTryOnImage = useCallback((slot) => {
    if (slot === 'model') {
      setModelImage((prev) => {
        if (prev?.previewUrl) URL.revokeObjectURL(prev.previewUrl);
        return null;
      });
    } else {
      setFabricImage((prev) => {
        if (prev?.previewUrl) URL.revokeObjectURL(prev.previewUrl);
        return null;
      });
    }
    clearGenerationResults();
  }, [clearGenerationResults]);

  const handleDrop = useCallback(
    (e) => {
      e.preventDefault();
      addReferenceFiles(e.dataTransfer.files);
    },
    [addReferenceFiles],
  );

  const handleGenerateGarments = useCallback(async () => {
    if (!canGenerateGarments) return;
    if (!isApiHealthy) {
      setImageError(t('panoramaWeaver.apiError'));
      return;
    }

    if (recolorFabric && pantoneInput.trim() && !applyPantoneLookup()) {
      return;
    }

    setImageError('');
    setVideoError('');
    clearGenerationResults();
    setStreamLogs([]);
    setStreamPhase('images');
    setStreamPanelOpen(false);
    setLoadingImages(true);

    const newSessionId = crypto.randomUUID();
    try {
      const images = await compressImagesForUpload(referenceImages.map(({ file }) => file));

      await runWorkflowJob(
        'fabric-weaver/images',
        {
          session_id: newSessionId,
          images,
          extra_constraints: garmentConstraints.trim(),
          include_grid: includeGrid,
          recolor_fabric: recolorFabric,
          fabric_color: fabricColor,
          fabric_pantone: pantoneResolved?.tcx ?? '',
          display_scene: displayScene,
          image_model: imageModel,
        },
        (event, data) => handleFabricWeaverEvent(event, data, 'images'),
      );
    } catch {
      setLoadingImages(false);
      setImageError(t('panoramaWeaver.unknownError'));
    }
  }, [
    applyPantoneLookup,
    canGenerateGarments,
    clearGenerationResults,
    garmentConstraints,
    handleFabricWeaverEvent,
    includeGrid,
    recolorFabric,
    fabricColor,
    pantoneInput,
    pantoneResolved,
    displayScene,
    imageModel,
    isApiHealthy,
    referenceImages,
    runWorkflowJob,
    t,
  ]);

  const handleGeneratePatterns = useCallback(async () => {
    if (!canGeneratePatterns) return;
    if (!isApiHealthy) {
      setPatternError(t('panoramaWeaver.apiError'));
      return;
    }

    if (recolorFabric && pantoneInput.trim() && !applyPantoneLookup()) {
      return;
    }

    setPatternError('');
    setVideoError('');
    clearGenerationResults();
    setStreamLogs([]);
    setStreamPhase('pattern_variations');
    setStreamPanelOpen(false);
    setLoadingPatterns(true);

    const newSessionId = crypto.randomUUID();
    try {
      const images = await compressImagesForUpload(referenceImages.map(({ file }) => file));

      await runWorkflowJob(
        'fabric-weaver/pattern-variations',
        {
          session_id: newSessionId,
          images,
          design_layers: patternLayers,
          recolor_fabric: recolorFabric,
          fabric_color: fabricColor,
          fabric_pantone: pantoneResolved?.tcx ?? '',
          image_model: imageModel,
        },
        (event, data) => handleFabricWeaverEvent(event, data, 'pattern_variations'),
      );
    } catch {
      setLoadingPatterns(false);
      setPatternError(t('panoramaWeaver.unknownError'));
    }
  }, [
    applyPantoneLookup,
    canGeneratePatterns,
    clearGenerationResults,
    patternLayers,
    fabricColor,
    handleFabricWeaverEvent,
    imageModel,
    isApiHealthy,
    pantoneInput,
    pantoneResolved,
    recolorFabric,
    referenceImages,
    runWorkflowJob,
    t,
  ]);

  const handleGenerateCad = useCallback(async (isIteration = false) => {
    if (isIteration ? !canIterateCad : !canGenerateCad) return;
    if (!isApiHealthy) {
      setCadError(t('panoramaWeaver.apiError'));
      return;
    }

    setCadError('');
    setVideoError('');
    if (isIteration) {
      setCadAnalysis('');
      setCadArtifacts([]);
    } else {
      clearGenerationResults();
      setCadFeedback('');
    }
    setStreamLogs([]);
    setStreamPhase('garment_cad');
    setStreamPanelOpen(false);
    setLoadingCad(true);

    const newSessionId = crypto.randomUUID();
    try {
      const images = referenceImages.length > 0
        ? await compressImagesForUpload(referenceImages.map(({ file }) => file))
        : [];

      await runWorkflowJob(
        'fabric-weaver/garment-cad',
        {
          session_id: newSessionId,
          images,
          user_requirement: cadRequirement,
          feedback: isIteration ? cadFeedback : '',
          current_prompt: isIteration ? cadCurrentPrompt : '',
          image_model: imageModel,
        },
        (event, data) => handleFabricWeaverEvent(event, data, 'garment_cad'),
      );
    } catch {
      setLoadingCad(false);
      setCadError(t('panoramaWeaver.unknownError'));
    }
  }, [
    cadCurrentPrompt,
    cadFeedback,
    cadRequirement,
    canGenerateCad,
    canIterateCad,
    clearGenerationResults,
    handleFabricWeaverEvent,
    imageModel,
    isApiHealthy,
    referenceImages,
    runWorkflowJob,
    t,
  ]);

  const handleGenerateTryOn = useCallback(async () => {
    if (!canGenerateTryOn || tryOnInFlightRef.current || loadingTryOn) return;
    if (!isApiHealthy) {
      setTryOnError(t('panoramaWeaver.apiError'));
      return;
    }

    tryOnInFlightRef.current = true;
    setTryOnError('');
    setVideoError('');

    if (tryOnFromFabric && recolorFabric && pantoneInput.trim() && !applyPantoneLookup()) {
      tryOnInFlightRef.current = false;
      return;
    }

    clearGenerationResults();
    setStreamLogs([]);
    setStreamPhase('try_on');
    setStreamPanelOpen(true);
    setLoadingTryOn(true);

    const newSessionId = crypto.randomUUID();
    try {
      const [modelPayload] = await compressImagesForUpload([modelImage.file]);
      const [fabricPayload] = await compressImagesForUpload([fabricImage.file]);

      await runWorkflowJob(
        'fabric-weaver/try-on',
        {
          session_id: newSessionId,
          model_image: modelPayload,
          fabric_image: fabricPayload,
          from_fabric: tryOnFromFabric,
          extra_constraints: tryOnFromFabric ? garmentConstraints.trim() : '',
          garment_description: tryOnFromFabric ? '' : tryOnGarmentDescription.trim(),
          category: tryOnFromFabric ? 'upper_body' : tryOnCategory,
          recolor_fabric: tryOnFromFabric && recolorFabric,
          fabric_color: fabricColor,
          fabric_pantone: pantoneResolved?.tcx ?? '',
          image_model: tryOnFromFabric ? imageModel : undefined,
        },
        (event, data) => handleFabricWeaverEvent(event, data, 'try_on'),
      );
    } catch (err) {
      setLoadingTryOn(false);
      if (err?.name === 'WorkflowInProgressError') {
        setTryOnError(err.message || t('panoramaWeaver.tryOnInProgress'));
      } else {
        setTryOnError(t('panoramaWeaver.unknownError'));
      }
    } finally {
      tryOnInFlightRef.current = false;
    }
  }, [
    applyPantoneLookup,
    canGenerateTryOn,
    clearGenerationResults,
    fabricColor,
    fabricImage,
    garmentConstraints,
    handleFabricWeaverEvent,
    imageModel,
    isApiHealthy,
    loadingTryOn,
    modelImage,
    pantoneInput,
    pantoneResolved,
    recolorFabric,
    runWorkflowJob,
    t,
    tryOnCategory,
    tryOnFromFabric,
    tryOnGarmentDescription,
  ]);

  const startVideoGeneration = useCallback(async () => {
    setVideoError('');
    setStreamPhase('video');
    setLoadingVideo(true);

    try {
      await runWorkflowJob(
        'fabric-weaver/video',
        {
          session_id: sessionId,
          selected_image: parseInt(selectedImage, 10),
          scene_description: sceneDescription.trim(),
          video_model: videoModel,
        },
        (event, data) => handleFabricWeaverEvent(event, data, 'video'),
      );
    } catch {
      setLoadingVideo(false);
      setVideoError(t('panoramaWeaver.unknownError'));
    }
  }, [
    handleFabricWeaverEvent,
    runWorkflowJob,
    sceneDescription,
    selectedImage,
    sessionId,
    t,
    videoModel,
  ]);

  const handleGenerateVideo = useCallback(() => {
    if (!sessionId) {
      setVideoError(t('panoramaWeaver.needImagesFirst'));
      return;
    }
    if (!sceneDescription.trim()) {
      setVideoError(t('panoramaWeaver.needScene'));
      return;
    }
    if (!isApiHealthy) {
      setVideoError(t('panoramaWeaver.apiError'));
      return;
    }

    requireVideo(startVideoGeneration);
  }, [
    isApiHealthy,
    requireVideo,
    sceneDescription,
    sessionId,
    startVideoGeneration,
    t,
  ]);

  const handleReset = useCallback(() => {
    setLoadingImages(false);
    setLoadingPatterns(false);
    setLoadingCad(false);
    setLoadingTryOn(false);
    setLoadingVideo(false);
    setSessionId(null);
    referenceImages.forEach(({ previewUrl }) => URL.revokeObjectURL(previewUrl));
    setReferenceImages([]);
    if (modelImage?.previewUrl) URL.revokeObjectURL(modelImage.previewUrl);
    if (fabricImage?.previewUrl) URL.revokeObjectURL(fabricImage.previewUrl);
    setModelImage(null);
    setFabricImage(null);
    setGarmentConstraints('');
    setPatternLayers(getDefaultPatternLayers(t));
    setIncludeGrid(true);
    setRecolorFabric(false);
    setFabricColor(DEFAULT_FABRIC_COLOR);
    setHexInput(DEFAULT_FABRIC_COLOR);
    setPantoneInput('');
    setPantoneResolved(null);
    setPantoneError('');
    setDisplayScene(DEFAULT_DISPLAY_SCENE);
    setAnalysis('');
    setPatternAnalysis('');
    setCadRequirement('');
    setCadFeedback('');
    setCadCurrentPrompt('');
    setCadAnalysis('');
    setCadArtifacts([]);
    setCadError('');
    setTryOnFromFabric(false);
    setTryOnGarmentDescription('');
    setTryOnCategory('upper_body');
    setImageArtifacts([]);
    setPatternArtifacts([]);
    setTryOnArtifacts([]);
    setTryOnGarmentArtifacts([]);
    setVideoArtifacts([]);
    setSelectedImage('1');
    setSceneDescription('');
    setImageError('');
    setPatternError('');
    setCadError('');
    setTryOnError('');
    setVideoError('');
    setStreamLogs([]);
    setStreamPanelOpen(false);
  }, [fabricImage, modelImage, referenceImages, t]);

  const streamPanelVisible = loadingImages || loadingPatterns || loadingCad || loadingTryOn || loadingVideo || streamLogs.length > 0;
  const streamPanelRunning = loadingImages || loadingPatterns || loadingCad || loadingTryOn || loadingVideo;
  const progressTitle = streamPhase === 'video'
    ? t('panoramaWeaver.progressTitleVideo')
    : streamPhase === 'pattern_variations'
      ? t('panoramaWeaver.progressTitlePattern')
      : streamPhase === 'garment_cad'
        ? t('panoramaWeaver.progressTitleCad')
      : streamPhase === 'try_on'
        ? t('panoramaWeaver.progressTitleTryOn')
        : t('panoramaWeaver.progressTitle');

  const fabricRecolorFields = (
    <div className="space-y-3">
      <label className="flex cursor-pointer items-start gap-3 rounded-lg border bg-muted/20 px-4 py-3">
        <input
          type="checkbox"
          className="mt-1 h-4 w-4 rounded border-border accent-primary"
          checked={recolorFabric}
          onChange={(e) => setRecolorFabric(e.target.checked)}
          disabled={isUploadBusy}
        />
        <span className="space-y-0.5">
          <span className="block text-sm font-medium">{t('panoramaWeaver.recolorFabricLabel')}</span>
          <span className="block text-xs text-muted-foreground">{t('panoramaWeaver.recolorFabricHint')}</span>
        </span>
      </label>
      {recolorFabric && (
        <div className="space-y-2 rounded-lg border bg-muted/20 px-4 py-3">
          <Label htmlFor="try-on-pantone-tcx">{t('panoramaWeaver.fabricColorLabel')}</Label>
          <div className="flex flex-wrap items-center gap-3">
            <label
              htmlFor="try-on-fabric-color"
              className="relative h-10 w-10 shrink-0 cursor-pointer overflow-hidden rounded-md border shadow-sm"
              style={{ backgroundColor: fabricColor }}
            >
              <input
                id="try-on-fabric-color"
                type="color"
                className="absolute inset-0 h-full w-full cursor-pointer opacity-0"
                value={fabricColor}
                onChange={(e) => handleColorPickerChange(e.target.value)}
                disabled={isUploadBusy}
              />
            </label>
            <Input
              id="try-on-pantone-tcx"
              className="min-w-[9rem] flex-1 font-mono uppercase"
              value={pantoneInput}
              placeholder={t('panoramaWeaver.pantonePlaceholder')}
              onChange={(e) => {
                setPantoneInput(e.target.value);
                setPantoneError('');
              }}
              onBlur={applyPantoneLookup}
              onKeyDown={(e) => {
                if (e.key === 'Enter') {
                  e.preventDefault();
                  applyPantoneLookup();
                }
              }}
              disabled={isUploadBusy}
              aria-label={t('panoramaWeaver.pantoneLabel')}
            />
            <Input
              className="w-28 font-mono uppercase"
              value={hexInput}
              onChange={(e) => setHexInput(e.target.value.toUpperCase())}
              onBlur={(e) => handleHexCommit(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === 'Enter') {
                  e.preventDefault();
                  handleHexCommit(e.target.value);
                }
              }}
              disabled={isUploadBusy}
              aria-label={t('panoramaWeaver.hexColorLabel')}
            />
          </div>
          {pantoneResolved && (
            <p className="text-xs text-muted-foreground">
              {t('panoramaWeaver.pantoneResolved', {
                name: pantoneResolved.name,
                tcx: pantoneResolved.tcx,
                hex: pantoneResolved.hex,
              })}
            </p>
          )}
          {pantoneError && (
            <p className="text-xs text-destructive">{pantoneError}</p>
          )}
          {!pantoneResolved && !pantoneError && (
            <p className="text-xs text-muted-foreground">{t('panoramaWeaver.fabricColorHint')}</p>
          )}
        </div>
      )}
    </div>
  );

  return (
    <div className="mx-auto max-w-3xl space-y-8">
      <header className="space-y-4">
        <div className="space-y-2">
          <p className="text-xs font-medium uppercase tracking-[0.2em] text-primary">{t('panoramaWeaver.eyebrow')}</p>
          <h1 className="font-serif text-4xl font-semibold">{t('panoramaWeaver.title')}</h1>
          <p className="text-muted-foreground">{t('panoramaWeaver.subtitle')}</p>
        </div>
        <div className="inline-flex rounded-lg border bg-muted/30 p-1">
          <Button
            type="button"
            variant={pageMode === PAGE_MODE_GARMENT ? 'default' : 'ghost'}
            size="sm"
            onClick={() => setPageMode(PAGE_MODE_GARMENT)}
            disabled={isUploadBusy || loadingVideo}
          >
            {t('panoramaWeaver.modeGarment')}
          </Button>
          <Button
            type="button"
            variant={pageMode === PAGE_MODE_TRY_ON ? 'default' : 'ghost'}
            size="sm"
            onClick={() => setPageMode(PAGE_MODE_TRY_ON)}
            disabled={isUploadBusy || loadingVideo}
          >
            {t('panoramaWeaver.modeTryOn')}
          </Button>
          <Button
            type="button"
            variant={pageMode === PAGE_MODE_PATTERN ? 'default' : 'ghost'}
            size="sm"
            onClick={() => setPageMode(PAGE_MODE_PATTERN)}
            disabled={isUploadBusy || loadingVideo}
          >
            {t('panoramaWeaver.modePattern')}
          </Button>
          <Button
            type="button"
            variant={pageMode === PAGE_MODE_GARMENT_CAD ? 'default' : 'ghost'}
            size="sm"
            onClick={() => setPageMode(PAGE_MODE_GARMENT_CAD)}
            disabled={isUploadBusy || loadingVideo}
          >
            {t('panoramaWeaver.modeGarmentCad')}
          </Button>
        </div>
      </header>

      <Card>
        <CardHeader>
          <div className="flex items-center gap-2">
            <ImageIcon className="h-5 w-5 text-primary" />
            <CardTitle>
              {pageMode === PAGE_MODE_PATTERN
                ? t('panoramaWeaver.patternSection')
                : pageMode === PAGE_MODE_GARMENT_CAD
                  ? t('panoramaWeaver.cadSection')
                : pageMode === PAGE_MODE_TRY_ON
                  ? t('panoramaWeaver.tryOnSection')
                  : t('panoramaWeaver.garmentSection')}
            </CardTitle>
          </div>
          {pageMode === PAGE_MODE_PATTERN && (
            <CardDescription>{t('panoramaWeaver.patternSectionHint')}</CardDescription>
          )}
          {pageMode === PAGE_MODE_GARMENT_CAD && (
            <CardDescription>{t('panoramaWeaver.cadSectionHint')}</CardDescription>
          )}
          {pageMode === PAGE_MODE_TRY_ON && (
            <CardDescription>{t('panoramaWeaver.tryOnSectionHint')}</CardDescription>
          )}
        </CardHeader>
        <CardContent className="space-y-4">
          {(imageError || patternError || tryOnError || cadError) && (
            <Alert variant="destructive">
              <AlertDescription>{imageError || patternError || tryOnError || cadError}</AlertDescription>
            </Alert>
          )}

          {pageMode === PAGE_MODE_TRY_ON ? (
            <>
              <Alert variant="info">
                <AlertDescription>{t('panoramaWeaver.tryOnPreserveAlert')}</AlertDescription>
              </Alert>

              <div className="grid gap-4 sm:grid-cols-2">
                {[
                  {
                    slot: 'model',
                    inputRef: modelFileInputRef,
                    image: modelImage,
                    title: t('panoramaWeaver.modelUploadTitle'),
                    hint: t('panoramaWeaver.modelUploadHint'),
                  },
                  {
                    slot: 'fabric',
                    inputRef: fabricFileInputRef,
                    image: fabricImage,
                    title: tryOnFromFabric
                      ? t('panoramaWeaver.fabricUploadTitle')
                      : t('panoramaWeaver.garmentUploadTitle'),
                    hint: tryOnFromFabric
                      ? t('panoramaWeaver.fabricUploadHint')
                      : t('panoramaWeaver.garmentUploadHint'),
                  },
                ].map(({ slot, inputRef, image, title, hint }) => (
                  <div key={slot} className="space-y-2">
                    <p className="text-sm font-medium">{title}</p>
                    <div
                      role="button"
                      tabIndex={0}
                      onDrop={(e) => {
                        e.preventDefault();
                        const file = e.dataTransfer.files?.[0];
                        if (file) setTryOnImageSlot(slot, file);
                      }}
                      onDragOver={(e) => e.preventDefault()}
                      onClick={() => !isUploadBusy && inputRef.current?.click()}
                      onKeyDown={(e) => e.key === 'Enter' && !isUploadBusy && inputRef.current?.click()}
                      className={cn(
                        'rounded-xl border-2 border-dashed border-border bg-muted/30 p-4 text-center transition-colors',
                        isUploadBusy ? 'cursor-default' : 'cursor-pointer hover:border-primary/50 hover:bg-muted/50',
                      )}
                    >
                      <input
                        ref={inputRef}
                        type="file"
                        accept="image/*"
                        hidden
                        onChange={(e) => {
                          const file = e.target.files?.[0];
                          if (file) setTryOnImageSlot(slot, file);
                          e.target.value = '';
                        }}
                      />
                      {image ? (
                        <div className="relative overflow-hidden rounded-lg border bg-background">
                          <img
                            src={image.previewUrl}
                            alt=""
                            className="aspect-[3/4] w-full object-contain"
                          />
                          {!isUploadBusy && (
                            <Button
                              type="button"
                              variant="ghost"
                              size="icon"
                              className="absolute right-1 top-1 h-7 w-7 bg-black/40 text-white hover:bg-black/60 hover:text-white"
                              onClick={(e) => {
                                e.stopPropagation();
                                removeTryOnImage(slot);
                              }}
                            >
                              <X className="h-4 w-4" />
                            </Button>
                          )}
                        </div>
                      ) : (
                        <div className="flex flex-col items-center gap-2 py-6">
                          <CloudUpload className="h-8 w-8 text-muted-foreground" />
                          <p className="text-sm text-muted-foreground">{hint}</p>
                        </div>
                      )}
                    </div>
                  </div>
                ))}
              </div>

              <label className="flex cursor-pointer items-start gap-3 rounded-lg border bg-muted/20 px-4 py-3">
                <input
                  type="checkbox"
                  className="mt-1 h-4 w-4 rounded border-border accent-primary"
                  checked={tryOnFromFabric}
                  onChange={(e) => setTryOnFromFabric(e.target.checked)}
                  disabled={isUploadBusy}
                />
                <span className="space-y-0.5">
                  <span className="block text-sm font-medium">{t('panoramaWeaver.tryOnFromFabricLabel')}</span>
                  <span className="block text-xs text-muted-foreground">{t('panoramaWeaver.tryOnFromFabricHint')}</span>
                </span>
              </label>

              {tryOnFromFabric ? (
                <>
                  <TextareaField
                    id="try-on-fabric-constraints"
                    label={t('panoramaWeaver.tryOnSilhouetteLabel')}
                    rows={2}
                    className="min-h-12 resize-y"
                    value={garmentConstraints}
                    placeholder={t('panoramaWeaver.tryOnSilhouettePlaceholder')}
                    onChange={(e) => setGarmentConstraints(e.target.value)}
                    disabled={isUploadBusy}
                  />
                  {fabricRecolorFields}
                </>
              ) : (
                <div className="grid gap-4 sm:grid-cols-2">
                  <TextareaField
                    id="try-on-garment-description"
                    label={t('panoramaWeaver.tryOnGarmentDescriptionLabel')}
                    rows={2}
                    className="min-h-12 resize-y sm:col-span-2"
                    value={tryOnGarmentDescription}
                    placeholder={t('panoramaWeaver.tryOnGarmentDescriptionPlaceholder')}
                    onChange={(e) => setTryOnGarmentDescription(e.target.value)}
                    disabled={isUploadBusy}
                  />
                  <div className="space-y-2 sm:col-span-2">
                    <Label htmlFor="try-on-category">{t('panoramaWeaver.tryOnCategoryLabel')}</Label>
                    <Select
                      value={tryOnCategory}
                      onValueChange={setTryOnCategory}
                      disabled={isUploadBusy}
                    >
                      <SelectTrigger id="try-on-category" aria-label={t('panoramaWeaver.tryOnCategoryLabel')}>
                        <SelectValue />
                      </SelectTrigger>
                      <SelectContent>
                        {TRY_ON_CATEGORY_OPTIONS.map((cat) => (
                          <SelectItem key={cat} value={cat}>
                            {t(`panoramaWeaver.tryOnCategory.${cat}`)}
                          </SelectItem>
                        ))}
                      </SelectContent>
                    </Select>
                  </div>
                </div>
              )}

              <Button
                className="w-full sm:w-auto"
                onClick={handleGenerateTryOn}
                disabled={!canGenerateTryOn || !isApiHealthy}
              >
                {loadingTryOn ? (
                  <>
                    <Loader2 className="animate-spin" />
                    {t('panoramaWeaver.generatingTryOn')}
                  </>
                ) : (
                  <>
                    <Sparkles />
                    {t('panoramaWeaver.generateTryOn')}
                  </>
                )}
              </Button>

              {loadingTryOn && (
                <p className="text-sm text-muted-foreground">
                  {t('panoramaWeaver.progressHintInline')}
                </p>
              )}

              {(hasTryOnGarmentImages || hasTryOnImages) && (
                <AgentArtifactGallery
                  artifacts={[
                    ...tryOnGarmentArtifacts.map((item) => ({
                      ...item,
                      section_name: t('panoramaWeaver.tryOnGarmentResultTitle'),
                    })),
                    ...tryOnArtifacts.map((item) => ({
                      ...item,
                      section_name: t('panoramaWeaver.tryOnResultLabel'),
                    })),
                  ]}
                  layout="try-on-row"
                />
              )}

              {hasTryOnImages && (
                <p className="mt-8 text-xs text-muted-foreground">{t('panoramaWeaver.tryOnDisclaimer')}</p>
              )}
            </>
          ) : (
            <>
          {isSingleReferenceMode ? (
            <div className="space-y-2">
              <p className="text-sm font-medium">
                {pageMode === PAGE_MODE_GARMENT_CAD
                  ? t('panoramaWeaver.cadUploadTitle')
                  : t('panoramaWeaver.patternUploadTitle')}
              </p>
              <div
                role="button"
                tabIndex={0}
                onDrop={handleDrop}
                onDragOver={(e) => e.preventDefault()}
                onClick={() => !isUploadBusy && fileInputRef.current?.click()}
                onKeyDown={(e) => e.key === 'Enter' && !isUploadBusy && fileInputRef.current?.click()}
                className={cn(
                  'rounded-xl border-2 border-dashed border-border bg-muted/30 text-center transition-colors',
                  referenceImages[0] ? 'mx-auto w-fit p-3' : 'p-4',
                  isUploadBusy
                    ? 'cursor-default'
                    : 'cursor-pointer hover:border-primary/50 hover:bg-muted/50',
                )}
              >
                <input
                  ref={fileInputRef}
                  type="file"
                  accept="image/*"
                  hidden
                  onChange={(e) => {
                    addReferenceFiles(e.target.files);
                    e.target.value = '';
                  }}
                />
                {referenceImages[0] ? (
                  <div className="relative w-[13rem] overflow-hidden rounded-lg border bg-background sm:w-[14rem]">
                      <img
                        src={referenceImages[0].previewUrl}
                        alt=""
                        className="aspect-[3/4] w-full object-contain"
                      />
                      {!isUploadBusy && (
                        <Button
                          type="button"
                          variant="ghost"
                          size="icon"
                          className="absolute right-1 top-1 h-7 w-7 bg-black/40 text-white hover:bg-black/60 hover:text-white"
                          onClick={(e) => {
                            e.stopPropagation();
                            removeReferenceImage(referenceImages[0].id);
                          }}
                        >
                          <X className="h-4 w-4" />
                        </Button>
                      )}
                    </div>
                ) : (
                  <div className="flex flex-col items-center gap-2 py-6">
                    <CloudUpload className="h-8 w-8 text-muted-foreground" />
                    <p className="text-sm text-muted-foreground">
                      {pageMode === PAGE_MODE_GARMENT_CAD
                        ? t('panoramaWeaver.cadUploadHint')
                        : t('panoramaWeaver.patternUploadHint')}
                    </p>
                  </div>
                )}
              </div>
            </div>
          ) : (
            <>
          <div
            role="button"
            tabIndex={0}
            onDrop={handleDrop}
            onDragOver={(e) => e.preventDefault()}
            onClick={() => !isUploadBusy && referenceImages.length < maxReferenceImages && fileInputRef.current?.click()}
            onKeyDown={(e) =>
              e.key === 'Enter'
              && !isUploadBusy
              && referenceImages.length < maxReferenceImages
              && fileInputRef.current?.click()
            }
            className={cn(
              'rounded-xl border-2 border-dashed border-border bg-muted/30 p-8 text-center transition-colors',
              isUploadBusy || referenceImages.length >= maxReferenceImages
                ? 'cursor-default'
                : 'cursor-pointer hover:border-primary/50 hover:bg-muted/50',
            )}
          >
            <input
              ref={fileInputRef}
              type="file"
              accept="image/*"
              multiple
              hidden
              onChange={(e) => {
                addReferenceFiles(e.target.files);
                e.target.value = '';
              }}
            />
            {isUploadBusy ? (
              <div className="flex flex-col items-center gap-3">
                <Loader2 className="h-8 w-8 animate-spin text-primary" />
                <p className="text-sm text-muted-foreground">{t('panoramaWeaver.generatingImages')}</p>
              </div>
            ) : (
              <div className="flex flex-col items-center gap-3">
                <CloudUpload className="h-10 w-10 text-muted-foreground" />
                <p className="font-medium">{t('panoramaWeaver.uploadTitle')}</p>
                <p className="text-sm text-muted-foreground">{t('panoramaWeaver.uploadHint')}</p>
                <p className="text-xs text-muted-foreground">
                  {t('panoramaWeaver.uploadCount', { current: referenceImages.length, max: maxReferenceImages })}
                </p>
              </div>
            )}
          </div>

          {referenceImages.length > 0 && (
            <div className="grid grid-cols-2 gap-3 sm:max-w-sm">
              {referenceImages.map(({ id, previewUrl }, index) => (
                <div key={id} className="relative overflow-hidden rounded-lg border bg-background">
                  <img
                    src={previewUrl}
                    alt=""
                    className="aspect-[3/4] max-h-44 w-full object-contain bg-muted/10"
                  />
                  <div className="absolute inset-x-0 top-0 flex items-center justify-between bg-gradient-to-b from-black/50 to-transparent px-2 py-1.5">
                    <span className="text-xs font-medium text-white">
                      {t('panoramaWeaver.referenceN', { n: index + 1 })}
                    </span>
                    {!isUploadBusy && (
                      <Button
                        type="button"
                        variant="ghost"
                        size="icon"
                        className="h-7 w-7 text-white hover:bg-white/20 hover:text-white"
                        onClick={(e) => {
                          e.stopPropagation();
                          removeReferenceImage(id);
                        }}
                      >
                        <X className="h-4 w-4" />
                      </Button>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}
            </>
          )}

          {pageMode === PAGE_MODE_GARMENT ? (
            <TextareaField
              id="garment-constraints"
              label={t('panoramaWeaver.constraintsLabel')}
              rows={1}
              className="min-h-12 resize-y"
              value={garmentConstraints}
              placeholder={t('panoramaWeaver.constraintsPlaceholder')}
              onChange={(e) => setGarmentConstraints(e.target.value)}
              disabled={isUploadBusy}
            />
          ) : null}

          {pageMode === PAGE_MODE_GARMENT && (
          <label className="flex cursor-pointer items-start gap-3 rounded-lg border bg-muted/20 px-4 py-3">
            <input
              type="checkbox"
              className="mt-1 h-4 w-4 rounded border-border accent-primary"
              checked={includeGrid}
              onChange={(e) => setIncludeGrid(e.target.checked)}
              disabled={isUploadBusy}
            />
            <span className="space-y-0.5">
              <span className="block text-sm font-medium">{t('panoramaWeaver.includeGridLabel')}</span>
              <span className="block text-xs text-muted-foreground">{t('panoramaWeaver.includeGridHint')}</span>
            </span>
          </label>
          )}

          {(pageMode === PAGE_MODE_GARMENT || pageMode === PAGE_MODE_PATTERN) && (
          <>
          <div className="grid gap-3 sm:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
            <label className="flex cursor-pointer items-start gap-3 rounded-lg border bg-muted/20 px-4 py-3">
              <input
                type="checkbox"
                className="mt-1 h-4 w-4 rounded border-border accent-primary"
                checked={recolorFabric}
                onChange={(e) => setRecolorFabric(e.target.checked)}
                disabled={isUploadBusy}
              />
              <span className="space-y-0.5">
                <span className="block text-sm font-medium">{t('panoramaWeaver.recolorFabricLabel')}</span>
                <span className="block text-xs text-muted-foreground">{t('panoramaWeaver.recolorFabricHint')}</span>
              </span>
            </label>

            {pageMode === PAGE_MODE_GARMENT && (
            <div className="flex items-center gap-3 rounded-lg border bg-muted/20 px-4 py-3">
              <Label htmlFor="display-scene" className="shrink-0 text-sm">
                {t('panoramaWeaver.displaySceneLabel')}
              </Label>
              <Select
                value={displayScene}
                onValueChange={setDisplayScene}
                disabled={isUploadBusy}
              >
                <SelectTrigger
                  id="display-scene"
                  className="h-9 min-w-0 flex-1 border-0 bg-transparent shadow-none focus:ring-0"
                  title={t('panoramaWeaver.displaySceneHint')}
                  aria-label={t('panoramaWeaver.displaySceneLabel')}
                >
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {DISPLAY_SCENE_OPTIONS.map((scene) => (
                    <SelectItem key={scene} value={scene}>
                      {t(`panoramaWeaver.displayScene.${scene}`)}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            )}
          </div>

          {recolorFabric && (
            <div className="space-y-2 rounded-lg border bg-muted/20 px-4 py-3">
              <Label htmlFor="pantone-tcx">{t('panoramaWeaver.fabricColorLabel')}</Label>
              <div className="flex flex-wrap items-center gap-3">
                <label
                  htmlFor="fabric-color"
                  className="relative h-10 w-10 shrink-0 cursor-pointer overflow-hidden rounded-md border shadow-sm"
                  style={{ backgroundColor: fabricColor }}
                >
                  <input
                    id="fabric-color"
                    type="color"
                    className="absolute inset-0 h-full w-full cursor-pointer opacity-0"
                    value={fabricColor}
                    onChange={(e) => handleColorPickerChange(e.target.value)}
                    disabled={isUploadBusy}
                  />
                </label>
                <Input
                  id="pantone-tcx"
                  className="min-w-[9rem] flex-1 font-mono uppercase"
                  value={pantoneInput}
                  placeholder={t('panoramaWeaver.pantonePlaceholder')}
                  onChange={(e) => {
                    setPantoneInput(e.target.value);
                    setPantoneError('');
                  }}
                  onBlur={applyPantoneLookup}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter') {
                      e.preventDefault();
                      applyPantoneLookup();
                    }
                  }}
                  disabled={isUploadBusy}
                  aria-label={t('panoramaWeaver.pantoneLabel')}
                />
                <Input
                  className="w-28 font-mono uppercase"
                  value={hexInput}
                  onChange={(e) => setHexInput(e.target.value.toUpperCase())}
                  onBlur={(e) => handleHexCommit(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter') {
                      e.preventDefault();
                      handleHexCommit(e.target.value);
                    }
                  }}
                  disabled={isUploadBusy}
                  aria-label={t('panoramaWeaver.hexColorLabel')}
                />
              </div>
              {pantoneResolved && (
                <p className="text-xs text-muted-foreground">
                  {t('panoramaWeaver.pantoneResolved', {
                    name: pantoneResolved.name,
                    tcx: pantoneResolved.tcx,
                    hex: pantoneResolved.hex,
                  })}
                </p>
              )}
              {pantoneError && (
                <p className="text-xs text-destructive">{pantoneError}</p>
              )}
              {!pantoneResolved && !pantoneError && (
                <p className="text-xs text-muted-foreground">{t('panoramaWeaver.fabricColorHint')}</p>
              )}
            </div>
          )}
          </>
          )}

          {pageMode === PAGE_MODE_GARMENT_CAD && (
            <TextareaField
              id="cad-requirement"
              label={t('panoramaWeaver.cadRequirementLabel')}
              rows={3}
              className="min-h-16 resize-y"
              value={cadRequirement}
              placeholder={t('panoramaWeaver.cadRequirementPlaceholder')}
              onChange={(e) => setCadRequirement(e.target.value)}
              disabled={isUploadBusy}
            />
          )}

          {pageMode === PAGE_MODE_PATTERN && (
            <div className="space-y-3">
              <p className="text-sm font-medium">
                {recolorFabric
                  ? t('panoramaWeaver.patternDesignSectionOptional')
                  : t('panoramaWeaver.patternDesignSectionRequired')}
              </p>
              <p className="text-xs text-muted-foreground">{t('panoramaWeaver.patternDesignSectionHint')}</p>
              {PATTERN_LAYER_KEYS.map((key) => (
                <TextareaField
                  key={key}
                  id={`pattern-layer-${key}`}
                  label={t(PATTERN_LAYER_I18N[key].label)}
                  rows={2}
                  className="min-h-10 resize-y"
                  value={patternLayers[key]}
                  maxLength={PATTERN_LAYER_MAX_LENGTH}
                  showCount
                  onChange={(e) => updatePatternLayer(key, e.target.value)}
                  disabled={isUploadBusy}
                />
              ))}
            </div>
          )}

          {pageMode === PAGE_MODE_GARMENT ? (
            <>
              <ModelSelector
                id="garment-image-model"
                type="image"
                value={imageModel}
                onChange={setImageModel}
                hasReference={referenceImages.length > 0}
              />
              <Button
                className="w-full sm:w-auto"
                onClick={handleGenerateGarments}
                disabled={!canGenerateGarments || !isApiHealthy}
              >
                {loadingImages ? (
                  <>
                    <Loader2 className="animate-spin" />
                    {t('panoramaWeaver.generatingImages')}
                  </>
                ) : (
                  <>
                    <Sparkles />
                    {t('panoramaWeaver.generateGarments')}
                  </>
                )}
              </Button>

              {loadingImages && (
                <p className="text-sm text-muted-foreground">
                  {t('panoramaWeaver.progressHintInline')}
                </p>
              )}

              {hasGarmentImages && <AgentArtifactGallery artifacts={imageArtifacts} layout="fabric-garments" />}

              {analysis && (
                <Accordion type="single" collapsible className="rounded-lg border px-4">
                  <AccordionItem value="analysis" className="border-none">
                    <AccordionTrigger className="py-3 hover:no-underline">
                      {t('panoramaWeaver.analysisTitle')}
                    </AccordionTrigger>
                    <AccordionContent>
                      <div className="prose prose-sm max-w-none text-muted-foreground dark:prose-invert">
                        <ReactMarkdown>{analysis}</ReactMarkdown>
                      </div>
                    </AccordionContent>
                  </AccordionItem>
                </Accordion>
              )}
            </>
          ) : pageMode === PAGE_MODE_PATTERN ? (
            <>
              <ModelSelector
                id="pattern-image-model"
                type="image"
                value={imageModel}
                onChange={setImageModel}
                hasReference={referenceImages.length > 0}
              />
              <Button
                className="w-full sm:w-auto"
                onClick={handleGeneratePatterns}
                disabled={!canGeneratePatterns || !isApiHealthy}
              >
                {loadingPatterns ? (
                  <>
                    <Loader2 className="animate-spin" />
                    {t('panoramaWeaver.generatingPatterns')}
                  </>
                ) : (
                  <>
                    <Sparkles />
                    {t('panoramaWeaver.generatePatterns')}
                  </>
                )}
              </Button>

              {loadingPatterns && (
                <p className="text-sm text-muted-foreground">
                  {t('panoramaWeaver.progressHintInline')}
                </p>
              )}

              <p className="text-xs text-muted-foreground">{t('panoramaWeaver.patternDraftDisclaimer')}</p>

              {hasPatternImages && (
                <AgentArtifactGallery
                  artifacts={patternArtifacts}
                  layout="fabric-garments"
                  accordionTitleKey="panoramaWeaver.patternResultsSection"
                />
              )}

              {patternAnalysis && (
                <Accordion type="single" collapsible className="rounded-lg border px-4">
                  <AccordionItem value="dna" className="border-none">
                    <AccordionTrigger className="py-3 hover:no-underline">
                      {t('panoramaWeaver.dnaTitle')}
                    </AccordionTrigger>
                    <AccordionContent>
                      <div className="prose prose-sm max-w-none text-muted-foreground dark:prose-invert">
                        <ReactMarkdown>{patternAnalysis}</ReactMarkdown>
                      </div>
                    </AccordionContent>
                  </AccordionItem>
                </Accordion>
              )}
            </>
          ) : pageMode === PAGE_MODE_GARMENT_CAD ? (
            <>
              <ModelSelector
                id="cad-image-model"
                type="image"
                value={imageModel}
                onChange={setImageModel}
                hasReference={referenceImages.length > 0}
              />
              <Button
                className="w-full sm:w-auto"
                onClick={() => handleGenerateCad(false)}
                disabled={!canGenerateCad || !isApiHealthy || loadingCad}
              >
                {loadingCad && !cadFeedback.trim() ? (
                  <>
                    <Loader2 className="animate-spin" />
                    {t('panoramaWeaver.generatingCad')}
                  </>
                ) : (
                  <>
                    <Sparkles />
                    {t('panoramaWeaver.generateCad')}
                  </>
                )}
              </Button>

              {loadingCad && (
                <p className="text-sm text-muted-foreground">
                  {t('panoramaWeaver.progressHintInline')}
                </p>
              )}

              <p className="text-xs text-muted-foreground">{t('panoramaWeaver.cadDraftDisclaimer')}</p>

              {hasCadImages && (
                <AgentArtifactGallery artifacts={cadArtifacts} layout="fabric-garments" />
              )}

              {cadAnalysis && (
                <Accordion type="single" collapsible className="rounded-lg border px-4">
                  <AccordionItem value="cad-prompt" className="border-none">
                    <AccordionTrigger className="py-3 hover:no-underline">
                      {t('panoramaWeaver.cadPromptTitle')}
                    </AccordionTrigger>
                    <AccordionContent>
                      <div className="prose prose-sm max-w-none text-muted-foreground dark:prose-invert">
                        <ReactMarkdown>{cadAnalysis}</ReactMarkdown>
                      </div>
                    </AccordionContent>
                  </AccordionItem>
                </Accordion>
              )}

              {(hasCadImages || cadCurrentPrompt) && (
                <div className="space-y-3 rounded-lg border bg-muted/20 px-4 py-3">
                  <TextareaField
                    id="cad-feedback"
                    label={t('panoramaWeaver.cadFeedbackLabel')}
                    rows={2}
                    className="min-h-10 resize-y"
                    value={cadFeedback}
                    placeholder={t('panoramaWeaver.cadFeedbackPlaceholder')}
                    onChange={(e) => setCadFeedback(e.target.value)}
                    disabled={isUploadBusy}
                  />
                  <Button
                    type="button"
                    variant="secondary"
                    className="w-full sm:w-auto"
                    onClick={() => handleGenerateCad(true)}
                    disabled={!canIterateCad || !isApiHealthy || loadingCad}
                  >
                    {loadingCad && cadFeedback.trim() ? (
                      <>
                        <Loader2 className="animate-spin" />
                        {t('panoramaWeaver.iteratingCad')}
                      </>
                    ) : (
                      t('panoramaWeaver.iterateCad')
                    )}
                  </Button>
                </div>
              )}
            </>
          ) : null}
            </>
          )}
        </CardContent>
      </Card>

      {(pageMode === PAGE_MODE_GARMENT || pageMode === PAGE_MODE_TRY_ON) && (
      <>
      <Separator />

      <Card>
        <CardHeader>
          <div className="flex flex-wrap items-center gap-2">
            <Film className="h-5 w-5 text-accent-foreground" />
            <CardTitle>{t('panoramaWeaver.videoSection')}</CardTitle>
            <CardDescription className="ml-0 w-full sm:ml-2 sm:w-auto">
              ({pageMode === PAGE_MODE_TRY_ON
                ? t('panoramaWeaver.videoOptionalTryOn')
                : t('panoramaWeaver.videoOptional')})
            </CardDescription>
          </div>
        </CardHeader>
        <CardContent className="space-y-4">
          {videoError && (
            <Alert variant="destructive">
              <AlertDescription>{videoError}</AlertDescription>
            </Alert>
          )}

          {!hasVideoSourceImages ? (
            <Alert variant="info">
              <AlertDescription>{t('panoramaWeaver.videoHintEmpty')}</AlertDescription>
            </Alert>
          ) : (
            <div className="space-y-4">
              <Alert variant="success">
                <AlertDescription>
                  {t('panoramaWeaver.videoHintReady', { count: videoSourceArtifacts.length })}
                </AlertDescription>
              </Alert>

              {videoSourceArtifacts.length > 1 && (
              <div className="space-y-3">
                <Label>{t('panoramaWeaver.selectImage')}</Label>
                <RadioGroup
                  className="flex flex-wrap gap-4"
                  value={selectedImage}
                  onValueChange={setSelectedImage}
                >
                  {videoSourceArtifacts.map((artifact, i) => (
                    <div key={i + 1} className="flex items-center gap-2">
                      <RadioGroupItem value={String(i + 1)} id={`img-${i + 1}`} />
                      <Label htmlFor={`img-${i + 1}`}>
                        {artifact.is_grid ? t('panoramaWeaver.gridImage') : t('panoramaWeaver.imageN', { n: i + 1 })}
                      </Label>
                    </div>
                  ))}
                </RadioGroup>
              </div>
              )}

              <ModelSelector
                id="video-model"
                type="video"
                value={videoModel}
                onChange={setVideoModel}
              />

              <div className="space-y-2">
                <Label htmlFor="scene">{t('panoramaWeaver.sceneLabel')}</Label>
                <Textarea
                  id="scene"
                  rows={3}
                  value={sceneDescription}
                  placeholder={t('panoramaWeaver.scenePlaceholder')}
                  onChange={(e) => setSceneDescription(e.target.value)}
                />
              </div>

              {billingEnabled && !videoAllowed && (
                <p className="text-xs text-muted-foreground">{t('billing.videoUpgrade.lockedHint')}</p>
              )}

              <Button
                onClick={handleGenerateVideo}
                disabled={loadingVideo || !isApiHealthy || !sceneDescription.trim()}
              >
                {loadingVideo ? (
                  <>
                    <Loader2 className="animate-spin" />
                    {t('panoramaWeaver.generatingVideo')}
                  </>
                ) : (
                  <>
                    <Film />
                    {t('panoramaWeaver.generateVideo')}
                  </>
                )}
              </Button>

              {videoArtifacts.length > 0 && <AgentArtifactGallery artifacts={videoArtifacts} />}
            </div>
          )}
        </CardContent>
      </Card>
      </>
      )}

      {(hasGarmentImages || hasPatternImages || hasTryOnImages || videoArtifacts.length > 0 || referenceImages.length > 0 || modelImage || fabricImage) && (
        <Button variant="outline" onClick={handleReset}>
          {t('common.reset')}
        </Button>
      )}

      <WorkflowStreamPanel
        visible={streamPanelVisible}
        isRunning={streamPanelRunning}
        open={streamPanelOpen}
        onOpenChange={setStreamPanelOpen}
        logs={streamLogs}
        phase={streamPhase}
        title={progressTitle}
        subtitle={streamPanelRunning ? t('panoramaWeaver.progressRunning') : t('panoramaWeaver.progressDone')}
      />

      <VideoUpgradeDialog
        open={upgradeOpen}
        onOpenChange={setUpgradeOpen}
        currentPlan={currentPlan}
        upgradePlan={upgradePlan}
        contactEmail={contactEmail}
      />
    </div>
  );
}
