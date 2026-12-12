# -*- coding: UTF-8 -*-
from meddl.backbones._logger import logger
from meddl.backbones.models.detection import maskrcnn_resnet50_fpn, maskrcnn_resnet101_fpn
from meddl.backbones.models.detection.faster_rcnn import FastRCNNPredictor
from meddl.backbones.models.detection.mask_rcnn import MaskRCNNPredictor


def get_instance_segmentation_model(num_classes, pretrained=True, backbone: str = 'resnet50', **kwargs):
    if backbone == 'resnet50':
        model = maskrcnn_resnet50_fpn(pretrained=pretrained, **kwargs)
    elif backbone == 'resnet101':
        model = maskrcnn_resnet101_fpn(pretrained=pretrained, **kwargs)
    else:
        raise ValueError(f'Backbone {backbone} not found!')
    logger.info(f"Using MaskRCNN model with backbone {backbone}.")
    in_features = model.roi_heads.box_predictor.cls_score.in_features
    model.roi_heads.box_predictor = FastRCNNPredictor(in_features, num_classes)

    in_features_mask = model.roi_heads.mask_predictor.conv5_mask.in_channels
    hidden_layer = 256
    model.roi_heads.mask_predictor = MaskRCNNPredictor(in_features_mask, hidden_layer, num_classes)
    # print(model)
    return model
