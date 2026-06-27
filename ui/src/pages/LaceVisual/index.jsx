import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  Box,
  Button,
  CircularProgress,
  Container,
  Divider,
  FormControl,
  FormControlLabel,
  FormLabel,
  Paper,
  Radio,
  RadioGroup,
  Stack,
  TextField,
  Typography,
  Alert,
} from '@mui/material';
import CloudUploadIcon from '@mui/icons-material/CloudUpload';
import ImageIcon from '@mui/icons-material/Image';
import MovieIcon from '@mui/icons-material/Movie';
import { ReadyState } from 'react-use-websocket';

import AgentArtifactGallery from '../../components/AgentArtifactGallery/index.jsx';
import { useWebSocketContext } from '../../contexts/WebSocketContext/index.jsx';

export default function LaceVisualPage() {
  const { sendJsonMessage, lastJsonMessage, readyState } = useWebSocketContext();
  const fileInputRef = useRef(null);

  const [loadingImages, setLoadingImages] = useState(false);
  const [loadingVideo, setLoadingVideo] = useState(false);
  const [sessionId, setSessionId] = useState(null);
  const [previewUrl, setPreviewUrl] = useState(null);
  const [analysis, setAnalysis] = useState('');
  const [imageArtifacts, setImageArtifacts] = useState([]);
  const [videoArtifacts, setVideoArtifacts] = useState([]);
  const [selectedImage, setSelectedImage] = useState('1');
  const [sceneDescription, setSceneDescription] = useState('');
  const [imageError, setImageError] = useState('');
  const [videoError, setVideoError] = useState('');

  const isWsReady = useMemo(() => readyState === ReadyState.OPEN, [readyState]);
  const hasGarmentImages = imageArtifacts.length > 0;

  useEffect(() => {
    if (!lastJsonMessage) return;
    const { event, data } = lastJsonMessage;
    if (data?.workflow !== 'lace_visual') return;

    const phase = data.phase;

    if (event === 'text_response' && phase === 'images' && data.text) {
      setAnalysis(data.text);
    }

    if (event === 'artifact') {
      if (phase === 'images') {
        setImageArtifacts((prev) => [...prev, data]);
      } else if (phase === 'video') {
        setVideoArtifacts((prev) => [...prev, data]);
      }
    }

    if (event === 'lace_visual_images_complete') {
      setSessionId(data.session_id);
      setLoadingImages(false);
      setImageError('');
    }

    if (event === 'lace_visual_video_complete') {
      setLoadingVideo(false);
      setVideoError('');
    }

    if (event === 'error') {
      const message = typeof data === 'string' ? data : data.message || '发生未知错误';
      if (phase === 'video') {
        setVideoError(message);
        setLoadingVideo(false);
      } else {
        setImageError(message);
        setLoadingImages(false);
      }
    }
  }, [lastJsonMessage]);

  const handleFileSelect = useCallback(
    (file) => {
      if (!file || !file.type.startsWith('image/')) {
        setImageError('请上传图片文件（JPEG 或 PNG）');
        return;
      }

      if (!isWsReady) {
        setImageError('WebSocket 未连接，请稍后重试');
        return;
      }

      setImageError('');
      setVideoError('');
      setImageArtifacts([]);
      setVideoArtifacts([]);
      setAnalysis('');
      setSessionId(null);
      setSelectedImage('1');

      const reader = new FileReader();
      reader.onload = () => setPreviewUrl(reader.result);
      reader.readAsDataURL(file);

      setLoadingImages(true);
      const newSessionId = crypto.randomUUID();

      const fileReader = new FileReader();
      fileReader.onload = () => {
        const base64 = fileReader.result.split(',')[1];
        sendJsonMessage({
          event: 'start_lace_visual',
          data: {
            session_id: newSessionId,
            image: base64,
            mime_type: file.type,
          },
        });
      };
      fileReader.readAsDataURL(file);
    },
    [isWsReady, sendJsonMessage],
  );

  const handleDrop = useCallback(
    (e) => {
      e.preventDefault();
      handleFileSelect(e.dataTransfer.files[0]);
    },
    [handleFileSelect],
  );

  const handleGenerateVideo = useCallback(() => {
    if (!sessionId) {
      setVideoError('请先生成成衣效果图');
      return;
    }
    if (!sceneDescription.trim()) {
      setVideoError('请填写视频场景描述');
      return;
    }

    setVideoError('');
    setLoadingVideo(true);
    sendJsonMessage({
      event: 'lace_visual_video',
      data: {
        session_id: sessionId,
        selected_image: parseInt(selectedImage, 10),
        scene_description: sceneDescription.trim(),
      },
    });
  }, [sessionId, sceneDescription, selectedImage, sendJsonMessage]);

  const handleReset = useCallback(() => {
    setLoadingImages(false);
    setLoadingVideo(false);
    setSessionId(null);
    setPreviewUrl(null);
    setAnalysis('');
    setImageArtifacts([]);
    setVideoArtifacts([]);
    setSelectedImage('1');
    setSceneDescription('');
    setImageError('');
    setVideoError('');
  }, []);

  return (
    <Box
      sx={{
        width: '100%',
        minHeight: '100vh',
        overflow: 'auto',
        background: 'linear-gradient(135deg, #0f0c29, #302b63, #24243e)',
      }}
    >
      <Container sx={{ py: 6 }}>
        <Paper elevation={4} sx={{ p: { xs: 3, md: 5 }, borderRadius: 3, maxWidth: 960, mx: 'auto' }}>
          <Stack spacing={5}>
            <Box>
              <Typography variant="h4" gutterBottom fontWeight={300} letterSpacing={2}>
                蕾丝视觉导演
              </Typography>
              <Typography variant="body1" color="text.secondary">
                上传蕾丝面料图生成成衣效果图，满意后可随时继续生成动态视频。两个功能相互独立，可按需使用。
              </Typography>
            </Box>

            {/* Section 1: Garment images */}
            <Stack spacing={3}>
              <Stack direction="row" alignItems="center" spacing={1}>
                <ImageIcon color="primary" />
                <Typography variant="h6">成衣生图</Typography>
              </Stack>

              {imageError && <Alert severity="error">{imageError}</Alert>}

              <Box
                onDrop={handleDrop}
                onDragOver={(e) => e.preventDefault()}
                onClick={() => !loadingImages && fileInputRef.current?.click()}
                sx={{
                  border: '2px dashed',
                  borderColor: loadingImages ? 'primary.main' : 'divider',
                  borderRadius: 2,
                  p: 5,
                  textAlign: 'center',
                  cursor: loadingImages ? 'default' : 'pointer',
                  bgcolor: 'background.default',
                  transition: 'border-color 0.2s',
                  '&:hover': { borderColor: loadingImages ? 'primary.main' : 'primary.light' },
                }}
              >
                <input
                  ref={fileInputRef}
                  type="file"
                  accept="image/*"
                  hidden
                  onChange={(e) => handleFileSelect(e.target.files[0])}
                />
                {loadingImages ? (
                  <Stack alignItems="center" spacing={2}>
                    <CircularProgress />
                    <Typography color="text.secondary">
                      正在解析蕾丝比例并生成 4 张成衣效果图，请稍候...
                    </Typography>
                  </Stack>
                ) : (
                  <Stack alignItems="center" spacing={2}>
                    <CloudUploadIcon sx={{ fontSize: 48, color: 'text.secondary' }} />
                    <Typography variant="h6">拖拽或点击上传面料图</Typography>
                    <Typography variant="body2" color="text.secondary">
                      蕾丝花样细节与人体对比图（JPEG / PNG）
                    </Typography>
                    {previewUrl && (
                      <Box
                        component="img"
                        src={previewUrl}
                        alt="预览"
                        sx={{ maxHeight: 180, maxWidth: '100%', mt: 1, borderRadius: 1 }}
                      />
                    )}
                  </Stack>
                )}
              </Box>

              {analysis && (
                <Alert severity="info" sx={{ whiteSpace: 'pre-wrap' }}>
                  <Typography variant="subtitle2" gutterBottom>
                    面料解析结果
                  </Typography>
                  {analysis}
                </Alert>
              )}

              {hasGarmentImages && (
                <AgentArtifactGallery artifacts={imageArtifacts} />
              )}
            </Stack>

            <Divider />

            {/* Section 2: Video generation (optional, linked via session) */}
            <Stack spacing={3}>
              <Stack direction="row" alignItems="center" spacing={1}>
                <MovieIcon color="secondary" />
                <Typography variant="h6">动态视频</Typography>
                <Typography variant="body2" color="text.secondary">
                  （可选，需先完成成衣生图）
                </Typography>
              </Stack>

              {videoError && <Alert severity="error">{videoError}</Alert>}

              {!hasGarmentImages ? (
                <Alert severity="info">
                  生成成衣图后，可在此选择满意的图片并描述场景，继续生成动态展示视频。
                </Alert>
              ) : (
                <Stack spacing={3}>
                  <Alert severity="success">
                    已生成 {imageArtifacts.length} 张成衣效果图。如需动态视频，请选择图片并描述场景。
                  </Alert>

                  <FormControl>
                    <FormLabel>选择参考成衣图</FormLabel>
                    <RadioGroup
                      row
                      value={selectedImage}
                      onChange={(e) => setSelectedImage(e.target.value)}
                    >
                      {imageArtifacts.map((_, i) => (
                        <FormControlLabel
                          key={i + 1}
                          value={String(i + 1)}
                          control={<Radio />}
                          label={`第 ${i + 1} 张`}
                        />
                      ))}
                    </RadioGroup>
                  </FormControl>

                  <TextField
                    label="视频场景描述"
                    placeholder="例如：模特走在巴黎街头、在极简工作室微风吹拂"
                    multiline
                    rows={3}
                    fullWidth
                    value={sceneDescription}
                    onChange={(e) => setSceneDescription(e.target.value)}
                  />

                  <Button
                    variant="contained"
                    color="secondary"
                    size="large"
                    endIcon={loadingVideo ? <CircularProgress size={20} color="inherit" /> : <MovieIcon />}
                    onClick={handleGenerateVideo}
                    disabled={loadingVideo || !isWsReady || !sceneDescription.trim()}
                    sx={{ alignSelf: 'flex-start' }}
                  >
                    {loadingVideo ? '正在生成视频...' : '生成动态展示视频'}
                  </Button>

                  {videoArtifacts.length > 0 && (
                    <AgentArtifactGallery artifacts={videoArtifacts} />
                  )}
                </Stack>
              )}
            </Stack>

            {(hasGarmentImages || videoArtifacts.length > 0) && (
              <Button variant="outlined" onClick={handleReset} sx={{ alignSelf: 'flex-start' }}>
                重新开始
              </Button>
            )}
          </Stack>
        </Paper>
      </Container>
    </Box>
  );
}
