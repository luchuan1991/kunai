# [kunai patch] PSA.forward 去掉原地切片赋值（上游在 torch>=1.9 反传报 inplace 错），语义不变。
# ---------------------------------------------------------------------------
# 来源：External-Attention-pytorch (MIT License, Copyright (c) 2021 xmu-xiaoma666)
#       原始路径：model/attention/PSA.py
# 迁移改动：仅重写 import（timm.* 工具函数 → 本地 .._compat 垫片），算法逻辑未改。
#           `if __name__ == '__main__'` 自测块保留，可 `python -m kunai_std.dl.pnp.zoo.attention.PSA` 直接跑。
# ---------------------------------------------------------------------------
import numpy as np
import torch
from torch import nn
from torch.nn import init



class PSA(nn.Module):

    def __init__(self, channel=512,reduction=4,S=4):
        super().__init__()
        self.S=S

        self.convs=[]
        for i in range(S):
            self.convs.append(nn.Conv2d(channel//S,channel//S,kernel_size=2*(i+1)+1,padding=i+1))

        self.se_blocks=[]
        for i in range(S):
            self.se_blocks.append(nn.Sequential(
                nn.AdaptiveAvgPool2d(1),
                nn.Conv2d(channel//S, channel // (S*reduction),kernel_size=1, bias=False),
                nn.ReLU(inplace=True),
                nn.Conv2d(channel // (S*reduction), channel//S,kernel_size=1, bias=False),
                nn.Sigmoid()
            ))
        
        self.softmax=nn.Softmax(dim=1)


    def init_weights(self):
        for m in self.modules():
            if isinstance(m, nn.Conv2d):
                init.kaiming_normal_(m.weight, mode='fan_out')
                if m.bias is not None:
                    init.constant_(m.bias, 0)
            elif isinstance(m, nn.BatchNorm2d):
                init.constant_(m.weight, 1)
                init.constant_(m.bias, 0)
            elif isinstance(m, nn.Linear):
                init.normal_(m.weight, std=0.001)
                if m.bias is not None:
                    init.constant_(m.bias, 0)

    def forward(self, x):
        b, c, h, w = x.size()

        #Step1:SPC module
        SPC_out=x.view(b,self.S,c//self.S,h,w) #bs,s,ci,h,w
        # [kunai patch] 上游写法是 for 循环里 `SPC_out[:,idx,:,:,:]=conv(...)`，
        # 对需要梯度的视图做原地赋值，在 torch>=1.9 反传时报
        # "one of the variables needed for gradient computation has been modified by an
        # inplace operation"。这里改为先收集再 stack，语义与原意完全一致（逐组卷积后拼回）。
        SPC_out=torch.stack(
            [conv(SPC_out[:,idx,:,:,:]) for idx,conv in enumerate(self.convs)], dim=1
        )

        #Step2:SE weight
        se_out=[]
        for idx,se in enumerate(self.se_blocks):
            se_out.append(se(SPC_out[:,idx,:,:,:]))
        SE_out=torch.stack(se_out,dim=1)
        SE_out=SE_out.expand_as(SPC_out)

        #Step3:Softmax
        softmax_out=self.softmax(SE_out)

        #Step4:SPA
        PSA_out=SPC_out*softmax_out
        PSA_out=PSA_out.view(b,-1,h,w)

        return PSA_out


if __name__ == '__main__':
    input=torch.randn(50,512,7,7)
    psa = PSA(channel=512,reduction=8)
    output=psa(input)
    a=output.view(-1).sum()
    a.backward()
    print(output.shape)

    
