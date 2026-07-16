/*
 * Decompiled with CFR 0.152.
 * 
 * Could not load the following classes:
 *  io.swagger.annotations.ApiModel
 *  io.swagger.annotations.ApiModelProperty
 */
package com.ssafy.api.request;

import io.swagger.annotations.ApiModel;
import io.swagger.annotations.ApiModelProperty;

@ApiModel(value="UserUpdatePatchRequest")
public class UserUpdatePatchReq {
    @ApiModelProperty(name="\uc18c\uc18d", example="SSAFY")
    String department;
    @ApiModelProperty(name="\uc9c1\ucc45", example="\uad50\uc721\uc0dd")
    String position;
    @ApiModelProperty(name="\uc774\ub984", example="\ud64d\uae38\ub3d9")
    String name;

    public String getDepartment() {
        return this.department;
    }

    public String getPosition() {
        return this.position;
    }

    public String getName() {
        return this.name;
    }

    public void setDepartment(String department) {
        this.department = department;
    }

    public void setPosition(String position) {
        this.position = position;
    }

    public void setName(String name) {
        this.name = name;
    }
}

